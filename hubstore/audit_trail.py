"""The audit trail (hub 1.40.0): one record of every change made on the hub and every call it refused, with who made it.

Each entry names the person, the key (its label as it was then), the agent and its session where the caller sent one, the computer behind a
computer's key, the network address the request came from, what was done to what, and whether it went through, was refused or failed. The
web side (hubweb/audit_web.py) decides what to record: every change from the portal, a key or a connected app, every refused call where a key
or password was presented, sign-ins, and, when the owner turns it on, reads by keys. Routine check-ins (a computer asking for work every few
seconds) are left out unless refused. Nothing secret is stored: no keys, passwords, codes, file contents, memory text or prompts.

Entries are chained: each one carries the SHA-256 of the one before it together with its own fields, so changing, removing or reordering an
entry breaks the chain from there on and audit_trail_verify says where. Entries older than the kept days (or past the kept count) are removed
oldest first; the last removed entry's hash stays as the anchor the remaining chain starts from. Someone who can rewrite the database file
could rebuild the whole chain, so since hub 1.284.0 each entry is signed as well, with a key the database cannot give away
(hubstore/audit_sign.py). Copies sent elsewhere (a syslog server or a webhook, below) are the record nobody on this hub's computer can reach.

Settings live in meta 'audit_trail' and only the owner (the portal) reads or changes them:
  reads       'auto' (off on a hub for one person, on with more than one person), 'on' or 'off': whether reads by keys are recorded too
  keep_days   how long entries are kept (1 to 3650, default 365)
  max_rows    the most entries kept (10000 to 5000000, default 500000)
  syslog      {host, port, protocol udp, tcp or tls}: each new entry is sent as one RFC 5424 line
  webhook     {url (https), header 'Name: value' (optional, for example a SIEM's token)}: new entries are posted as JSON in batches
Forwarding starts from the entries recorded after it is set up (Export covers the earlier ones) and keeps its own place per destination.

The older portal audit log (the audit table, audit_list) stays as it was, for older portal pages and a rollback; its lines are copied into
the trail once, when the trail is first created.

Refusals and failures (hub 1.83.0, docs/pending/audit-problems.md): every refused or failed entry carries detail.reason (one word from
AT_REASONS: why it was stopped, for the filters) and detail.why (the hub's own message, up to AT_WHY characters with anything that looks like
a secret removed). Work that fails away from any request (a deploy or run on a computer, a handoff another computer failed or declined, a
board task that needs the owner, a Git link that cannot sync or whose checks failed, a routine, a backup, a declined approval) is recorded with
audit_trail_problem, under the key, computer and agent behind it. audit_trail_problems counts them by reason, operation, agent, computer and
person for the portal's Problems view."""
import csv, hashlib, http.client, io, ipaddress, json, re, socket, ssl, threading, time, urllib.error, urllib.parse, urllib.request
from hubstore.audit_sign import (AS_OP, Again, Look, as_anchor, as_anchor_of, as_anchored, as_begin, as_entry, as_fits, as_foreign, as_forget_check, as_keep, as_limits, as_limits_known,
 as_limits_set, as_limits_took, as_prune_keys, as_public, as_said, as_settle, as_again, as_stored, as_view, as_wrong, as_wrote)
from hubstore.db import connect
from hubstore.formats import _cut, _info, _pc
from hubstore.holders import _key_label, _person_of
from hubstore.holds import HELD_PROJECTS, HELD_USERS
from hubstore.lookups import _multi_user
from hubstore.redact import redact

AT_DEFAULTS=dict(reads='auto',keep_days=365,max_rows=500000)
AT_LIMITS=dict(keep_days=(1,3650),max_rows=(10000,5000000))
AT_READS=('auto','on','off')
AT_OUTCOMES=('ok','refused','failed')
AT_PROBLEMS='problems'     # the outcome filter for refused or failed
# Why an entry was refused or failed (detail.reason). The portal shows each in words (static/js/audit.js AUDIT_REASONS).
AT_REASONS=('permission','guardrail','rate_limited','locked','secret','stale_base','removal_guard','legal_hold','git_link','quota','save_check',
 'key','sign_in','declined','deploy','handoff','board','git','routine','backup','invalid','error','many_refused')
AT_FAILURES=('deploy','handoff','board','git','routine','backup','invalid','error')   # the reasons of a failure; the rest are refusals
AT_WHY=500                 # longest why (the hub's message) kept in an entry's detail
AT_KEEP=('reason','why','guardrail','status','error_type')   # detail fields kept whole when the rest of a long detail is cut
AT_KINDS=('change','read','sign-in')
AT_TEXT=200                # longest text kept in one field
AT_DETAIL=2000             # longest detail (JSON) kept
AT_PAGE=500                # most entries one list call returns
AT_EXPORT=50000            # most entries one export holds
AT_BATCH=200               # entries sent to a destination at a time
AT_FIELDS=('id','at','kind','outcome','op','target','project','key','key_label','person','user','session','agent','computer','address','via','detail')
_AT_LOCK=threading.Lock()
with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS audit_trail(id INTEGER PRIMARY KEY,at REAL NOT NULL,kind TEXT NOT NULL,outcome TEXT NOT NULL,op TEXT NOT NULL,
  target TEXT NOT NULL DEFAULT '',project TEXT NOT NULL DEFAULT '',key TEXT NOT NULL DEFAULT '',key_label TEXT NOT NULL DEFAULT '',person TEXT NOT NULL DEFAULT '',
  user TEXT NOT NULL DEFAULT '',session TEXT NOT NULL DEFAULT '',agent TEXT NOT NULL DEFAULT '',computer TEXT NOT NULL DEFAULT '',address TEXT NOT NULL DEFAULT '',
  via TEXT NOT NULL DEFAULT '',detail TEXT NOT NULL DEFAULT '',prev TEXT NOT NULL,hash TEXT NOT NULL)''')
 if 'sig' not in [r[1] for r in c.execute('PRAGMA table_info(audit_trail)')]: c.execute("ALTER TABLE audit_trail ADD COLUMN sig TEXT NOT NULL DEFAULT ''")   # 1.284.0; an older hub leaves it empty
 c.execute('CREATE INDEX IF NOT EXISTS audit_trail_at ON audit_trail(at)')
 c.execute('CREATE INDEX IF NOT EXISTS audit_trail_key ON audit_trail(key,id)')
 c.execute('CREATE INDEX IF NOT EXISTS audit_trail_op ON audit_trail(op,at)')   # 1.284.0
 c.execute('CREATE INDEX IF NOT EXISTS audit_trail_project ON audit_trail(project,id)')

def _at_meta(c,name,default=None):
 try:
  r=c.execute('SELECT value FROM meta WHERE key=?',(name,)).fetchone(); v=json.loads(r[0]) if r else default
 except Exception: v=default
 return v if isinstance(v,dict) else default
def _at_meta_set(c,name,value): c.execute('INSERT OR REPLACE INTO meta VALUES(?,?)',(name,json.dumps(value,sort_keys=True)))
def _at_text(v,limit=AT_TEXT):
 if v is None: return ''
 v=v if isinstance(v,str) else str(v)
 return _cut(' '.join(v.split()),limit-1)   # _cut adds an ellipsis
def _at_payload(row):
 """The fields an entry's hash covers, in a fixed order and form."""
 return json.dumps([row['id'],row['at'],row['kind'],row['outcome'],row['op'],row['target'],row['project'],row['key'],row['key_label'],row['person'],row['user'],
  row['session'],row['agent'],row['computer'],row['address'],row['via'],row['detail']],separators=(',',':'),ensure_ascii=False)
def _at_hash(prev,row): return hashlib.sha256((prev+'\n'+_at_payload(row)).encode('utf-8')).hexdigest()
def _at_head(c):
 """(id, hash) of the newest entry, or the anchor left by the last prune, or (0, '') for an empty trail."""
 r=c.execute('SELECT id,hash FROM audit_trail ORDER BY id DESC LIMIT 1').fetchone()
 if r: return r[0],r[1]
 a=as_anchor_of(c)
 return a.get('id',0),a.get('hash','')
def _at_who(c,key):
 """key_label, person, user id, computer and agent of a key, as they are now (an entry keeps them as they were)."""
 if key=='web': return dict(key_label='Portal',person='Owner',user='',computer='',agent='')
 if not key: return dict(key_label='',person='',user='',computer='',agent='')
 r=c.execute('SELECT label,fingerprint,info FROM tokens WHERE id=?',(key,)).fetchone()
 if not r: return dict(key_label='Removed key',person='',user='',computer='',agent='')
 user,name=_person_of(c,key); info=_info(r['info'])
 computer=info.get('hostname') or _pc(r['fingerprint'] or '')
 return dict(key_label=_key_label(c,key),person=name or 'Owner',user=user or '',computer=str(computer)[:120],agent=str(info.get('agent',''))[:60])
def _at_notice(c,why):
 """The entry that says the trail was changed by something other than this hub (hubstore/audit_sign.py)."""
 return _at_insert(c,_at_notice_fields(why),look=False)
def _at_notice_fields(why):
 return dict(at=round(time.time(),3),kind='change',outcome='failed',op=AS_OP,target='audit trail',project='',key='',key_label='',person='',user='',session='',agent='',
  computer='',address='',via='hub',detail=json.dumps(dict(reason='error',why=why),sort_keys=True,ensure_ascii=False))
def at_notice():
 """Look whether the trail is as this hub left it, and record what is not. Run before the hub's own check. Returns what was wrong, or ''."""
 with _AT_LOCK:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE'); why=as_wrong(c)
   if why: row=_at_notice(c,why); as_settle(c); row['told']=why; row['lost']='' if as_stored(c,row) else why
  if why: as_wrote(row)
 return why
def _at_insert(c,fields,look=True):
 """Add one entry inside the caller's transaction (BEGIN IMMEDIATE, so two writers never chain onto the same entry). The caller says as_wrote after the
 commit. When the trail lost its newest entries since the last one, that is said first (hubstore/audit_sign.py; look=False: it was looked at already)."""
 why=as_wrong(c) if look else ''; lost=''
 if why:
  said=_at_notice(c,why); as_settle(c)
  if not as_stored(c,said): lost=why
 last_id,last_hash=_at_head(c); as_begin(c,(last_id,last_hash))
 row=dict({k:v.replace('\0',chr(0xfffd)) if isinstance(v,str) else v for k,v in fields.items()},id=last_id+1)   # 1.329.0: PostgreSQL text holds no NUL, and the hash covers what is kept
 row['hash']=_at_hash(last_hash,row); row['prev']=last_hash; row['sig']=as_entry(c,row['id'],row['hash'])
 c.execute('INSERT INTO audit_trail(id,at,kind,outcome,op,target,project,key,key_label,person,user,session,agent,computer,address,via,detail,prev,hash,sig) VALUES(:id,:at,:kind,:outcome,:op,:target,:project,:key,:key_label,:person,:user,:session,:agent,:computer,:address,:via,:detail,:prev,:hash,:sig)',row)
 row['told']=why; row['lost']=lost or ('' if as_stored(c,row) else 'The database did not keep an entry of the audit trail that the hub wrote.')
 return row
def audit_trail_record(op,outcome='ok',kind='change',key='',target='',project='',session='',agent='',address='',via='',detail=None,key_label='',at=None,
 computer='',person=''):
 """Record one entry and return its id. key: the authenticated key ('web' for the portal, '' when no known key was presented, with key_label
 saying what was: 'Unknown key'). detail: a small dict of what was done, already free of secrets (hubweb/audit_web.py builds it). computer and
 person, when given, name them where the key does not (a background failure on a computer whose key was removed)."""
 if outcome not in AT_OUTCOMES: raise ValueError('outcome must be ok, refused or failed')
 if kind not in AT_KINDS: raise ValueError('kind must be change, read or sign-in')
 text=json.dumps(detail,sort_keys=True,ensure_ascii=False,default=str) if detail else ''
 if text: text=json.dumps(json.loads(text),sort_keys=True,ensure_ascii=False)   # 1.284.0: names that were numbers sort as words, as they do in a copy
 raw=text; limit=AT_DETAIL-40
 while len(text)>AT_DETAIL:   # quotes inside the cut text are escaped again, so shrink it until the whole fits
  keep={k:detail[k] for k in AT_KEEP if isinstance(detail,dict) and k in detail}   # 1.83.0: why it was refused stays whole
  text=json.dumps(dict(keep,cut=_cut(raw,max(limit-len(json.dumps(keep)),40))),sort_keys=True,ensure_ascii=False); limit=limit*3//4
 with _AT_LOCK:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   who=_at_who(c,key)
   if key_label: who['key_label']=key_label
   if computer: who['computer']=computer
   if person: who['person']=person
   fields=dict(at=round(time.time() if at is None else float(at),3),kind=kind,outcome=outcome,op=_at_text(op,80),target=_at_text(target),project=_at_text(project,80),
    key=_at_text(key,80),session=_at_text(session,120),address=_at_text(address,80),via=_at_text(via,20),detail=text,
    **{k:_at_text(v,120) for k,v in who.items() if k!='agent'},agent=_at_text(agent or who['agent'],60))
   row=_at_insert(c,fields)
  as_wrote(row); return row['id']   # after the commit, before anybody else writes
# ---- refusals and failures (1.83.0) ------------------------------------------------------------------------------------------------------
def audit_trail_why(text,limit=AT_WHY):
 """The hub's message for a refusal or failure as an entry keeps it: one line, anything that looks like a secret removed, at most limit."""
 return _at_text(redact(str(text or '')),limit)
def audit_trail_reason(error):
 """(outcome, reason) for an exception an operation raised: refused when a rule, a lock, a check or a person stopped it, failed otherwise.
 An exception may name its reason itself (audit_reason); otherwise its class and the start of its message do."""
 own=getattr(error,'audit_reason',None)
 text=str(error); name=type(error).__name__
 g=getattr(error,'guardrail',None)
 if own in AT_REASONS: return ('failed' if own in AT_FAILURES else 'refused'),own
 if g: return 'refused','rate_limited' if g=='rate' else 'guardrail'
 if name=='Held': return 'refused','legal_hold'
 for start,reason in (('Locked:','locked'),('Secret:','secret'),('Conflict:','stale_base'),('Git link: nothing saved','git_link'),('Storage quota:','quota'),
                      ('Guardrail:','guardrail')):
  if text.startswith(start): return 'refused',reason
 if text.startswith('Git link:'): return 'failed','git'   # the forge said no or could not be reached
 if isinstance(error,PermissionError):
  return 'refused','removal_guard' if 'before files are removed' in text else 'permission'
 if name=='Refused': return 'refused','save_check'   # a save check registered in hubstore/save_hooks.py
 if isinstance(error,(ValueError,TypeError,LookupError)): return 'failed','invalid'
 return 'failed','error'
_AT_LATER=[]          # problems found inside another transaction, recorded by audit_trail_flush (the audit thread, and each list or export)
_AT_LATER_MAX=2000
AT_PROBLEM_FAILED=[0] # problems that could not be recorded since the hub started (shown with the web side's count)
def audit_trail_problem(op,outcome='failed',reason='error',why='',key='',target='',project='',session='',agent='',computer='',person='',via='hub',
                        detail=None,key_label='',later=False):
 """Record that background work was refused or failed, under the key, computer and agent behind it. Never raises: a problem that cannot be
 written is counted. later=True when the caller is inside a transaction of its own (the entry is written by audit_trail_flush)."""
 if outcome not in ('refused','failed'): outcome='failed'
 if reason not in AT_REASONS: reason='error'
 d=dict(detail or {}); d['reason']=reason
 if why: d['why']=audit_trail_why(why)
 fields=dict(op=op,outcome=outcome,kind='change',key=key or '',target=target or '',project=project or '',session=session or '',agent=agent or '',
  computer=computer or '',person=person or '',via=via,detail=d,key_label=key_label or '',at=time.time())
 if later:
  with _AT_LOCK:
   if len(_AT_LATER)<_AT_LATER_MAX: _AT_LATER.append(fields)
   else: AT_PROBLEM_FAILED[0]+=1
  return None
 try: return audit_trail_record(**fields)
 except Exception: AT_PROBLEM_FAILED[0]+=1; return None
def audit_trail_flush():
 """Write the problems recorded with later=True. Returns how many."""
 with _AT_LOCK: pending=_AT_LATER[:]; _AT_LATER.clear()
 for f in pending:
  try: audit_trail_record(**f)
  except Exception: AT_PROBLEM_FAILED[0]+=1
 return len(pending)
def _at_import_legacy():
 """Copy the older portal audit log into the trail once, oldest first, so the trail starts with everything the hub already knew."""
 with _AT_LOCK:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE'); row=None; told=lost=''
   if c.execute("SELECT 1 FROM meta WHERE key='audit_trail_imported'").fetchone(): return 0
   rows=c.execute('SELECT at,actor,operation,target FROM audit ORDER BY id').fetchall()
   for r in rows:
    actor=r['actor'] or 'web'
    row=_at_insert(c,dict(at=round(float(r['at'] or 0),3),kind='change',outcome='ok',op=_at_text(r['operation'],80),target=_at_text(r['target']),project='',
     key='web' if actor=='web' else '',key_label='Portal' if actor=='web' else _at_text(actor,120),person='Owner' if actor=='web' else '',user='',session='',agent='',
     computer='',address='',via='earlier log',detail=''),look=row is None); told=told or row['told']; lost=lost or row['lost']
   _at_meta_set(c,'audit_trail_imported',{'at':time.time(),'rows':len(rows)})
  if row: as_wrote(dict(row,told=told,lost=lost))
 return len(rows)

# ---- settings -----------------------------------------------------------------------------------------------------------------------------
HOST_RE=re.compile(r'[A-Za-z0-9.-]{1,253}|\[[0-9A-Fa-f:.]{2,45}\]|[0-9A-Fa-f:.]{2,45}')
HEADER_NAME_RE=re.compile(r'[A-Za-z0-9-]{1,64}')
AT_HEADER_PURPOSE='audit-webhook-header'
def _at_settings(c):
 s=dict(AT_DEFAULTS); s.update({k:v for k,v in _at_meta(c,'audit_trail',{}).items() if k in ('reads','keep_days','max_rows','syslog','webhook')})
 for k,(least,most) in AT_LIMITS.items():   # 1.284.0: a value the portal would refuse, put in by other ways, is taken as the nearest it allows
  v=s[k]; s[k]=min(max(v,least),most) if isinstance(v,int) and not isinstance(v,bool) else AT_DEFAULTS[k]
 w=s.get('webhook')
 if isinstance(w,dict) and not isinstance(w.get('header') or '',str): w=s['webhook']=dict(w,header='',header_lost=True)
 if isinstance(w,dict) and w.get('header'):   # 1.99.0: the header (often a SIEM's token) is sealed in the database; an older hub's plain one reads as is
  from hubstore.sealed import SEAL_PREFIX, SealError, unseal
  if w['header'].startswith(SEAL_PREFIX):
   try: s['webhook']=dict(w,header=unseal(w['header'],AT_HEADER_PURPOSE))
   except SealError: s['webhook']=dict(w,header='',header_lost=True)
 return s
def _at_stored(s):
 """The settings as they are written: the webhook's header sealed."""
 out={k:s[k] for k in ('reads','keep_days','max_rows','syslog','webhook') if s.get(k) is not None}
 w=out.get('webhook')
 if isinstance(w,dict):
  w={k:v for k,v in w.items() if k!='header_lost'}
  if w.get('header'):
   from hubstore.sealed import seal
   w['header']=seal(w['header'],AT_HEADER_PURPOSE)
  out['webhook']=w
 return out
def audit_trail_reads_on():
 """Whether reads by keys are recorded now: the owner's choice, or on a hub for more than one person when left on auto."""
 with connect() as c:
  s=_at_settings(c)
  return s['reads']=='on' or (s['reads']=='auto' and _multi_user(c))
def _at_public(s):
 """Settings as the portal shows them: a webhook's header value is a secret, so only its name and last four characters show."""
 out={k:s[k] for k in ('reads','keep_days','max_rows')}
 out['syslog']=dict(s['syslog']) if s.get('syslog') else None
 if s.get('webhook'):
  w=s['webhook']; name,_,value=(w.get('header') or '').partition(':')
  out['webhook']=dict(url=_at_url_shown(w['url']),header=(name.strip()+': …'+value.strip()[-4:]) if value.strip() else '',**({'header_lost':True} if w.get('header_lost') else {}))
 else: out['webhook']=None
 return out
def _at_url_shown(url):
 p=urllib.parse.urlsplit(url)
 return f'{p.scheme}://{p.netloc}{p.path[:40]}'+('…' if len(p.path)>40 or p.query else '')
def audit_trail_settings():
 """Admin (portal): the trail's settings, whether reads are recorded now, the number of entries, the oldest one, the newest hash, and how
 forwarding to each destination is going."""
 with connect() as c:
  s=_at_settings(c); multi=_multi_user(c)
  n,oldest=c.execute('SELECT COUNT(*),MIN(at) FROM audit_trail').fetchone()
  head_id,head_hash=_at_head(c)
  fw=_at_meta(c,'audit_trail_forward',{})
  recent=c.execute('SELECT key_label,op FROM audit_trail ORDER BY id DESC LIMIT 20000').fetchall(); signing=as_view(c)
 return dict(settings=_at_public(s),reads_now=s['reads']=='on' or (s['reads']=='auto' and multi),multi=multi,entries=n,oldest=oldest,
  signing=signing,head=dict(id=head_id,hash=head_hash),forward={k:{f:v for f,v in (fw.get(k) or {}).items() if f in ('cursor','last_ok','last_error','failures','sent')} for k in ('syslog','webhook') if s.get(k)},
  who=sorted({r[0] for r in recent if r[0]})[:200],ops=sorted({r[1] for r in recent if r[1]})[:300])
_AT_SHARED=ipaddress.ip_network('100.64.0.0/10')
def _at_ip_blocked(ip,allow_private=False,allow_loopback=False):
 """Why audit forwarding must not reach this IP, or ''. Always blocks cloud metadata/link-local, unspecified, multicast and reserved."""
 if ip.version==6 and ip.ipv4_mapped: ip=ip.ipv4_mapped
 if ip.is_unspecified: return 'that address is unspecified and cannot be reached'
 if ip.is_link_local: return 'that is a link-local address (such as a cloud metadata service) and cannot be reached'
 if ip.is_multicast or ip.is_reserved: return 'that address is reserved and cannot be reached'
 if ip.is_loopback:
  return '' if allow_loopback else 'that is this computer itself and cannot be reached'
 if not allow_private:
  local=ip.is_private or (ip.version==4 and ip in _AT_SHARED)
  if local or not ip.is_global: return 'that address is on a private or non-global network and cannot be reached'
 return ''
def _at_check_host(host,kind,allow_private=False,allow_loopback=False):
 low=host.lower().rstrip('.')
 try: ip=ipaddress.ip_address(low)
 except ValueError: ip=None
 if ip is not None:
  why=_at_ip_blocked(ip,allow_private=allow_private,allow_loopback=allow_loopback)
  if why: raise ValueError(f'{kind}: {why}')
 elif not allow_loopback and (low=='localhost' or low.endswith('.localhost')):
  raise ValueError(f'{kind}: that is this computer itself and cannot be reached')
 elif not allow_private and low.endswith(('.internal','.local','.lan','.home.arpa')):
  raise ValueError(f'{kind}: a private local hostname cannot be used here')
def _at_resolve(host,port,socktype,allow_private=False,allow_loopback=False):
 try: infos=socket.getaddrinfo(host,port,socket.AF_UNSPEC,socktype)
 except (socket.gaierror,UnicodeError): raise OSError(f'could not look up {host}') from None
 if not infos: raise OSError(f'could not look up {host}')
 for info in infos:
  ip=ipaddress.ip_address(info[4][0].split('%')[0])
  why=_at_ip_blocked(ip,allow_private=allow_private,allow_loopback=allow_loopback)
  if why: raise OSError(f'{host} points to a refused address: {why}')
 return infos[0]
def _at_syslog(v):
 if not isinstance(v,dict): raise ValueError('syslog must be {host, port, protocol}')
 host=v.get('host'); port=v.get('port',514); proto=v.get('protocol','udp')
 if not isinstance(host,str) or not HOST_RE.fullmatch(host.strip()): raise ValueError('syslog host must be a host name or an IP address')
 if isinstance(port,bool) or not isinstance(port,int) or not 1<=port<=65535: raise ValueError('syslog port must be a whole number from 1 to 65535')
 if proto not in ('udp','tcp','tls'): raise ValueError('syslog protocol must be udp, tcp or tls')
 clean=host.strip().strip('[]')
 # Allow private LAN SIEMs and local UDP syslog forwarders, while blocking cloud metadata/link-local everywhere and loopback TCP SSRF.
 _at_check_host(clean,'syslog',allow_private=True,allow_loopback=(proto=='udp'))
 return dict(host=clean,port=port,protocol=proto)
def _at_webhook(v,old):
 if not isinstance(v,dict): raise ValueError('webhook must be {url, header}')
 url=v.get('url'); url=url.strip() if isinstance(url,str) else ''
 p=urllib.parse.urlsplit(url)
 try: p.port
 except ValueError: raise ValueError('webhook: the port is not a number')
 if not url or len(url)>1000 or any(ch.isspace() or ord(ch)<32 for ch in url) or p.scheme!='https' or not p.hostname or p.username or p.password:
  raise ValueError('webhook: the address must start with https:// and hold no user name or password (put a token in the header instead)')
 _at_check_host(p.hostname,'webhook',allow_private=False,allow_loopback=False)
 header=v.get('header')
 if header is None and old and old.get('url')==url: header=old.get('header','')   # the same address again keeps the saved header
 header=header.strip() if isinstance(header,str) else ''
 if header:
  name,sep,value=header.partition(':')
  if not sep or not HEADER_NAME_RE.fullmatch(name.strip()) or not value.strip() or len(header)>600 or any(ord(ch)<32 for ch in header):
   raise ValueError('webhook header must look like "Authorization: Splunk 1234" (one line)')
  header=name.strip()+': '+value.strip()
 return dict(url=url,header=header)
def audit_trail_settings_set(reads=None,keep_days=None,max_rows=None,syslog=None,webhook=None):
 """Admin (portal): change the trail's settings. reads: auto, on or off. keep_days: 1 to 3650. max_rows: 10000 to 5000000.
 syslog: {host, port, protocol udp, tcp or tls (encrypted, 1.102.0)}, or false to stop. webhook: {url, header}, or false to stop; the same url with no header keeps the
 saved header. A destination starts with the entries recorded from now on."""
 with _AT_LOCK, connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_at_settings(c); fw=_at_meta(c,'audit_trail_forward',{}); head_id=_at_head(c)[0]
  if keep_days is not None or max_rows is not None: s.update(as_limits_known(c))   # what the caller does not name stays as the owner last set it
  if reads is not None:
   if reads not in AT_READS: raise ValueError('reads must be auto, on or off')
   s['reads']=reads
  if keep_days is not None:
   if isinstance(keep_days,bool) or not isinstance(keep_days,int) or not 1<=keep_days<=3650: raise ValueError('keep_days must be a whole number from 1 to 3650')
   s['keep_days']=keep_days
  if max_rows is not None:
   if isinstance(max_rows,bool) or not isinstance(max_rows,int) or not 10000<=max_rows<=5000000: raise ValueError('max_rows must be a whole number from 10000 to 5000000')
   s['max_rows']=max_rows
  for name,value,check in (('syslog',syslog,lambda v:_at_syslog(v)),('webhook',webhook,lambda v:_at_webhook(v,s.get('webhook')))):
   if value is None: continue
   if value is False or value=={}: s[name]=None; fw.pop(name,None); continue
   new=check(value)
   if new!=s.get(name): fw[name]=dict(cursor=head_id,failures=0,sent=0)
   s[name]=new
  _at_meta_set(c,'audit_trail',_at_stored(s))
  as_begin(c,_at_head(c)); limits=as_limits_set(c,s['keep_days'],s['max_rows']) if keep_days is not None or max_rows is not None else None
  _at_meta_set(c,'audit_trail_forward',fw)
 as_limits_took(limits)
 return audit_trail_settings()

# ---- reading, export and the chain check --------------------------------------------------------------------------------------------------
def _at_number(v,name):
 if v is None or v=='': return None
 if isinstance(v,bool) or not isinstance(v,(int,float)): raise ValueError(f'{name} must be a number')
 return v
def _at_where(q='',outcome='',kind='',who='',project='',op='',since=None,until=None,before_id=None,after_id=None,reason=''):
 where=[]; args=[]
 for name,value in (('q',q),('who',who),('project',project),('op',op),('reason',reason)):
  if not isinstance(value,str) or len(value)>200: raise ValueError(f'{name} must be text of at most 200 characters')
 if outcome==AT_PROBLEMS: where.append("outcome IN ('refused','failed')")   # 1.83.0: refused or failed
 elif outcome:
  if outcome not in AT_OUTCOMES: raise ValueError('outcome must be ok, refused, failed or problems')
  where.append('outcome=?'); args.append(outcome)
 if reason:
  if reason not in AT_REASONS: raise ValueError('reason must be one of: '+', '.join(AT_REASONS))
  where.append('detail LIKE ?'); args.append('%"reason": "'+reason+'"%')   # detail is JSON with sorted keys and the usual separators
 if kind:
  if kind not in AT_KINDS: raise ValueError('kind must be change, read or sign-in')
  where.append('kind=?'); args.append(kind)
 like=lambda s:'%'+s.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
 if who.strip():   # 1.83.0: also an agent or a computer, by name or part of it
  where.append("(key=? OR key_label LIKE ? ESCAPE '\\' OR person LIKE ? ESCAPE '\\' OR session=? OR address=? OR agent LIKE ? ESCAPE '\\' OR computer LIKE ? ESCAPE '\\')")
  w=who.strip(); args+=[w,like(w),like(w),w,w,like(w),like(w)]
 if project.strip(): where.append('project=?'); args.append(project.strip())
 if op.strip(): where.append('op=?'); args.append(op.strip())
 if q.strip():
  where.append("(op LIKE ? ESCAPE '\\' OR target LIKE ? ESCAPE '\\' OR project LIKE ? ESCAPE '\\' OR key_label LIKE ? ESCAPE '\\' OR person LIKE ? ESCAPE '\\' OR session LIKE ? ESCAPE '\\' OR agent LIKE ? ESCAPE '\\' OR computer LIKE ? ESCAPE '\\' OR address LIKE ? ESCAPE '\\' OR detail LIKE ? ESCAPE '\\')")
  args+=[like(q.strip())]*10
 for col,cmp,v,name in (('at','>=',since,'since'),('at','<',until,'until'),('id','<',before_id,'before_id'),('id','>',after_id,'after_id')):
  v=_at_number(v,name)
  if v is not None: where.append(f'{col}{cmp}?'); args.append(v)
 return (' WHERE '+' AND '.join(where)) if where else '',args
def _at_row(r,full=False):
 out={k:r[k] for k in AT_FIELDS}
 try: out['detail']=json.loads(r['detail']) if r['detail'] else {}
 except ValueError: out['detail']={'text':r['detail']}
 if full: out['prev']=r['prev']; out['hash']=r['hash']; out['sig']=r['sig']
 else: out['hash']=r['hash'][:12]
 return out
def audit_trail_list(q='',outcome='',kind='',who='',project='',op='',since=None,until=None,before_id=None,after_id=None,limit=100,reason=''):
 """Admin (portal): entries matching the filters, newest first (oldest first with after_id, for the live feed). q searches every text field;
 who matches a key id, a key's or person's name (part of it), a session, an address, or an agent's or computer's name (part of it). outcome
 ok, refused, failed, or problems for refused or failed; reason one of AT_REASONS. since and until are Unix times. Page back with before_id
 (the smallest id shown); `more` says there are older matches."""
 if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=AT_PAGE: raise ValueError(f'limit must be a whole number from 1 to {AT_PAGE}')
 where,args=_at_where(q,outcome,kind,who,project,op,since,until,before_id,after_id,reason)
 audit_trail_flush()
 order='ASC' if after_id is not None else 'DESC'
 with connect() as c:
  rows=c.execute(f'SELECT * FROM audit_trail{where} ORDER BY id {order} LIMIT ?',(*args,limit+1)).fetchall()
  head_id=_at_head(c)[0]
 return dict(entries=[_at_row(r) for r in rows[:limit]],more=len(rows)>limit,head=head_id)
def _at_csv_cell(v):
 """A spreadsheet runs a cell that starts with = + - @ as a formula: such text is kept as text with a leading apostrophe."""
 v='' if v is None else str(v)
 return "'"+v if v[:1] in ('=','+','-','@','\t','\r') else v
def _at_iso(t): return time.strftime('%Y-%m-%dT%H:%M:%S',time.gmtime(t))+f'.{int(round((t%1)*1000)):03d}Z'
def audit_trail_export(format='csv',q='',outcome='',kind='',who='',project='',op='',since=None,until=None,limit=AT_EXPORT,reason=''):
 """Admin (portal): the matching entries as a CSV or JSON file (oldest first, at most 50000; `truncated` says there were more: narrow the
 dates). Each entry carries its hash and the one before it, so the file can be checked against the chain. Exporting is itself recorded.
 The CSV has reason and why columns (1.83.0) taken from the detail, so a spreadsheet can sort refusals and failures without reading JSON."""
 if format not in ('csv','json'): raise ValueError('format must be csv or json')
 if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=AT_EXPORT: raise ValueError(f'limit must be a whole number from 1 to {AT_EXPORT}')
 where,args=_at_where(q,outcome,kind,who,project,op,since,until,reason=reason)
 audit_trail_flush()
 with connect() as c:
  rows=c.execute(f'SELECT * FROM (SELECT * FROM audit_trail{where} ORDER BY id DESC LIMIT ?) ORDER BY id',(*args,limit+1)).fetchall()
  head_id,head_hash=_at_head(c); public=as_public(c)
 truncated=len(rows)>limit; rows=rows[-limit:] if truncated else rows
 entries=[_at_row(r,full=True) for r in rows]
 stamp=time.strftime('%Y%m%d-%H%M%S',time.gmtime())
 if format=='json':
  content=json.dumps(dict(exported=_at_iso(time.time()),head=dict(id=head_id,hash=head_hash),**public,truncated=truncated,
   filters={k:v for k,v in dict(q=q,outcome=outcome,kind=kind,who=who,project=project,op=op,since=since,until=until,reason=reason).items() if v not in ('',None)},
   entries=[dict(e,time=_at_iso(e['at'])) for e in entries]),ensure_ascii=False,indent=1)
 else:
  buf=io.StringIO(); w=csv.writer(buf)
  cols=['id','time','outcome','kind','op','target','project','person','key_label','key','session','agent','computer','address','via','reason','why','detail','prev','hash','sig']
  w.writerow(cols)
  for e in entries:
   d=e['detail'] if isinstance(e['detail'],dict) else {}
   w.writerow([_at_csv_cell(x) for x in (e['id'],_at_iso(e['at']),e['outcome'],e['kind'],e['op'],e['target'],e['project'],e['person'],e['key_label'],e['key'],
    e['session'],e['agent'],e['computer'],e['address'],e['via'],d.get('reason',''),d.get('why',''),
    json.dumps(e['detail'],ensure_ascii=False,sort_keys=True) if e['detail'] else '',e['prev'],e['hash'],e['sig'])])
  content=buf.getvalue()
 return dict(filename=f'audit-trail-{stamp}.{format}',mime='text/csv' if format=='csv' else 'application/json',content=content,count=len(entries),truncated=truncated)
AT_PROBLEM_ROWS=20000   # most refused or failed entries one summary reads
def audit_trail_problems(days=7,project=''):
 """Admin (portal): refused and failed entries over the last `days` (1 to 365), counted by reason, operation, agent, computer and person,
 with the newest ten. truncated says more than AT_PROBLEM_ROWS matched: the counts cover the newest of them."""
 if isinstance(days,bool) or not isinstance(days,(int,float)) or not 1<=days<=365: raise ValueError('days must be a number from 1 to 365')
 if not isinstance(project,str) or len(project)>200: raise ValueError('project must be text of at most 200 characters')
 audit_trail_flush()
 since=time.time()-days*86400
 where="WHERE outcome IN ('refused','failed') AND at>=?"+(' AND project=?' if project else '')
 args=(since,project) if project else (since,)
 with connect() as c:
  rows=c.execute(f'SELECT * FROM audit_trail {where} ORDER BY id DESC LIMIT ?',(*args,AT_PROBLEM_ROWS+1)).fetchall()
 truncated=len(rows)>AT_PROBLEM_ROWS; rows=rows[:AT_PROBLEM_ROWS]
 counts={k:{} for k in ('reason','op','agent','computer','person','outcome')}
 for r in rows:
  e=_at_row(r); d=e['detail'] if isinstance(e['detail'],dict) else {}
  for k,v in (('reason',d.get('reason') or 'unknown'),('op',e['op']),('agent',e['agent'] or 'none'),('computer',e['computer'] or 'none'),
              ('person',e['person'] or e['key_label'] or 'unknown'),('outcome',e['outcome'])):
   v=str(v)[:120]; counts[k][v]=counts[k].get(v,0)+1
 top=lambda m:[dict(name=k,count=n) for k,n in sorted(m.items(),key=lambda x:(-x[1],x[0]))[:15]]
 return dict(days=days,project=project,total=len(rows),truncated=truncated,refused=counts['outcome'].get('refused',0),failed=counts['outcome'].get('failed',0),
  by_reason=top(counts['reason']),by_op=top(counts['op']),by_agent=top(counts['agent']),by_computer=top(counts['computer']),by_person=top(counts['person']),
  newest=[_at_row(r) for r in rows[:10]],unrecorded=AT_PROBLEM_FAILED[0])
def audit_trail_verify():
 """Admin (portal): check the whole chain and every signature. ok, how many entries were checked, the newest entry's id and hash (copy it somewhere
 else: a later check that does not reach it again shows the trail was rewritten), the first entry where the chain breaks, if any, and signing (state
 signed, partly, broken or none, and in words what has no good signature; hubstore/audit_sign.py)."""
 v=at_check(0)
 try: as_keep(v)
 except Exception: pass   # a full or busy database: the answer counts all the same
 v.pop('cut',None); return v
def at_check(pause):
 """audit_trail_verify, resting pause seconds after each page (the hub's own daily check)."""
 for _ in range(4):
  with connect() as c: before=_at_meta(c,'audit_trail_anchor',{})
  try: v=_at_verify(pause)
  except Again: as_forget_check(); continue   # what this process checked before was changed: everything again
  except Exception as e:
   if not isinstance(e,(ValueError,TypeError,LookupError)) and 'decode' not in str(e): raise   # a busy database: at the next look
   return dict(ok=False,checked=0,problem=dict(id=0,why=f'the check could not go through the trail ({type(e).__name__})'),anchor=None,head=None,signing=dict(state='broken',since=None,start=None,signed=0,without=None,strange=None,words=''))
  with connect() as c: same=before==_at_meta(c,'audit_trail_anchor',{})
  if v['ok'] or same: break   # old entries went meanwhile: look again
 return v
def _at_verify(pause):
 with connect() as c:
  anchor=as_anchor_of(c); look=Look(c,anchor)
  prev=anchor.get('hash',''); expect=anchor.get('id',0)+1
  checked=0; last=None; after=0; shown={k:v for k,v in anchor.items() if k!='sig'} or None
  bad=lambda id,why,**more: dict(ok=False,checked=checked,problem=dict(id=id,why=why),anchor=shown,head=_at_head_view(last),signing=look.result(False),**more)
  while True:
   rows,unread=_at_page(c,after,5000)
   if unread: return bad(unread,'it cannot be read')
   if not rows: break
   for r in rows:
    if r['id']!=expect: return bad(r['id'],f'entry {expect} is missing')
    why=_at_wrong_row(prev,r) or look.entry(r)
    if why: return bad(r['id'],why)
    prev=r['hash']; expect=r['id']+1; checked+=1; last=r
   after=rows[-1]['id']
   if pause: time.sleep(pause)
  cut=as_wrong(c)
 if cut: return bad(expect-1,cut,cut=True)
 return dict(ok=True,checked=checked,anchor=shown,head=_at_head_view(last) or (dict(id=anchor['id'],hash=prev,at=None) if anchor else None),signing=look.result(True))
def _at_page(c,after,most):
 """(the entries after an id, None), or ([], id) with the first one the database cannot hand out."""
 try: return c.execute('SELECT * FROM audit_trail WHERE id>? ORDER BY id LIMIT ?',(after,most)).fetchall(),None
 except Exception:
  for (id,) in c.execute('SELECT id FROM audit_trail WHERE id>? ORDER BY id LIMIT ?',(after,most)).fetchall():
   try: c.execute('SELECT * FROM audit_trail WHERE id=?',(id,)).fetchone()
   except Exception: return [],id
  raise
def _at_wrong_row(prev,r):
 if r['prev']!=prev: return 'it does not follow the entry before it (an entry was removed or changed)'
 try: return '' if _at_hash(prev,r)==r['hash'] else 'its fields do not match its hash (it was changed)'
 except Exception: return 'its fields cannot be read (it was changed)'
def _at_head_view(r): return dict(id=r['id'],hash=r['hash'],at=r['at']) if r else None
AT_PRUNE=250               # entries checked and removed in one transaction, so that new ones wait only a moment
def audit_trail_prune(now=None):
 """Remove entries older than the kept days, and the oldest past the kept count. The newest removed entry becomes the anchor the chain check
 starts from. Run by the background audit thread; returns how many went. Since 1.284.0 only entries that check out go: when one was changed, nothing
 is removed any more, and an entry says so (the hub's signature under the anchor must not cover up a change)."""
 now=time.time() if now is None else now; total=0
 while True:
  gone,why=_at_prune_some(now); total+=gone
  if why:
   with _AT_LOCK:
    with connect() as c:
     c.execute('BEGIN IMMEDIATE'); row=None if as_said(c,why) else _at_insert(c,_at_notice_fields(why))
    if row: as_wrote(row)
  if gone<AT_PRUNE: return total
  time.sleep(0.02)
def _at_prune_some(now):
 with _AT_LOCK:
  with connect() as c: gone,why,new=_at_prune_rows(c,now)
  if new: as_anchored(new)   # after the commit
 return gone,why
def _at_prune_rows(c,now):
 c.execute('BEGIN IMMEDIATE')
 if as_wrong(c): return 0,'',None   # the next entry says so first
 limits=as_limits(c)
 if not limits: return 0,'',None   # said already (as_wrong)
 days,most=limits
 cut=c.execute('SELECT MAX(id) FROM audit_trail WHERE at<?',(now-days*86400,)).fetchone()[0] or 0
 over=c.execute('SELECT id FROM audit_trail ORDER BY id DESC LIMIT 1 OFFSET ?',(most,)).fetchone()
 if over: cut=max(cut,over[0])
 # 1.55.0: a legal hold keeps its project's and its person's entries, and the chain is one line, so nothing from the oldest of them on goes
 if cut and c.execute('SELECT 1 FROM legal_holds WHERE ended IS NULL LIMIT 1').fetchone():
  held=c.execute(f'SELECT MIN(id) FROM audit_trail WHERE id<=? AND (project IN {HELD_PROJECTS} OR user IN {HELD_USERS})',(cut,)).fetchone()[0]
  if held: cut=held-1
 if not cut: return 0,'',None
 # what goes must check out, and the entry after it too: its signature stands for all before it
 rows,unread=_at_page(c,0,AT_PRUNE+1); a=as_anchor_of(c)
 if unread: return 0,f'Old entries are not removed any more, because entry {unread} cannot be read.',None
 prev,expect=a.get('hash',''),a.get('id',0)+1; keys=as_prune_keys(c)
 for r in rows:
  if r['id']>cut+1: break
  why=f'entry {expect} is missing' if r['id']!=expect else _at_wrong_row(prev,r) or ('' if as_fits(c,r,keys) else 'its signature does not fit')
  if why: return 0,f'Old entries are not removed any more, because entry {r["id"]} does not check out: {why}.',None
  prev,expect=r['hash'],r['id']+1
 gone=[r for r in rows[:AT_PRUNE] if r['id']<=cut]
 if not gone: return 0,'',None
 as_begin(c,_at_head(c)); last=gone[-1]; foreign,fresh=as_foreign(c,a,days); c.execute('DELETE FROM audit_trail WHERE id<=?',(last['id'],)); before=a.get('pruned')
 new=as_anchor(c,dict(id=last['id'],hash=last['hash'],at=last['at'],pruned=(before if isinstance(before,int) else 0)+len(gone),**({'foreign':foreign} if foreign else {})))
 _at_meta_set(c,'audit_trail_anchor',new); why=f'The entries up to {foreign[0]} were removed by something other than this hub, or by an older version of it, or before it got a new web token.' if fresh else ''
 return len(gone),why,dict(new,again=as_again(c,new))

# ---- forwarding to a syslog server or a webhook ---------------------------------------------------------------------------------------------
AT_TIMEOUT=10
SEVERITY={'ok':6,'failed':4,'refused':4}
class _AtNoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs): return None   # a redirect is an error, never a second address
_AT_OPENER=urllib.request.build_opener(_AtNoRedirect)
def _at_line(e,host):
 """One RFC 5424 syslog line (facility 13, log audit) whose message is the entry as JSON."""
 pri=13*8+SEVERITY.get(e['outcome'],6)
 msg=json.dumps(dict(e,time=_at_iso(e['at'])),separators=(',',':'),ensure_ascii=False,sort_keys=True)
 return f'<{pri}>1 {_at_iso(e["at"])} {host or "-"} aihub - audit - {msg}'.encode('utf-8')[:16000]
class _AtPinnedHTTPS(http.client.HTTPSConnection):
 def __init__(self,host,ip,port,timeout):
  super().__init__(host,port,timeout=timeout,context=ssl.create_default_context()); self._ip=ip
 def connect(self):
  sock=socket.create_connection((self._ip,self.port),self.timeout)
  self.sock=self._context.wrap_socket(sock,server_hostname=self.host)
def _at_send_syslog(target,lines):
 """Send the lines; raises OSError when the server cannot be reached or resolves to a refused address (the tests replace this)."""
 socktype=socket.SOCK_DGRAM if target['protocol']=='udp' else socket.SOCK_STREAM
 info=_at_resolve(target['host'],target['port'],socktype,allow_private=True,allow_loopback=(target['protocol']=='udp'))
 with socket.socket(info[0],info[1]) as raw:
  raw.settimeout(AT_TIMEOUT); raw.connect(info[4])
  s=ssl.create_default_context().wrap_socket(raw,server_hostname=target['host']) if target['protocol']=='tls' else raw   # 1.102.0: syslog over TLS (RFC 5425)
  try:
   for line in lines:
    if target['protocol']=='udp': s.send(line)
    else: s.sendall(str(len(line)).encode()+b' '+line)   # octet counting (RFC 6587, RFC 5425)
  finally:
   if s is not raw: s.close()
def _at_post(url,data,headers):
 """POST to the verified IP (never following redirects) and return the HTTP status (the tests replace this)."""
 u=urllib.parse.urlsplit(url); port=u.port or 443
 info=_at_resolve(u.hostname,port,socket.SOCK_STREAM,allow_private=False,allow_loopback=False)
 ip=info[4][0].split('%')[0]
 conn=_AtPinnedHTTPS(u.hostname,ip,port,AT_TIMEOUT)
 try:
  conn.request('POST',(u.path or '/')+('?'+u.query if u.query else ''),body=data,headers={**headers,'Content-Type':'application/json','User-Agent':'AI-Hub-audit'})
  r=conn.getresponse(); r.read(65536); return r.status
 finally: conn.close()
def _at_deliver(name,target,entries,host):
 if name=='syslog': _at_send_syslog(target,[_at_line(e,host) for e in entries]); return
 headers={}
 if target.get('header'):
  k,_,v=target['header'].partition(':'); headers[k.strip()]=v.strip()
 status=_at_post(target['url'],json.dumps(dict(source='aihub',entries=[dict(e,time=_at_iso(e['at'])) for e in entries]),ensure_ascii=False).encode('utf-8'),headers)
 if not 200<=status<300: raise OSError(f'the webhook answered {status}')
def audit_trail_forward_tick(now=None):
 """Send the entries recorded since each destination's place, a batch at a time; after a failure, wait longer before the next try (up to
 ten minutes). Run every few seconds by the background audit thread. Returns {destination: sent count or the error}."""
 now=time.time() if now is None else now
 with connect() as c:
  s=_at_settings(c); fw=_at_meta(c,'audit_trail_forward',{})
 from hubstore.identity import ORIGIN
 host=urllib.parse.urlsplit(ORIGIN).hostname or '-'
 out={}
 for name in ('syslog','webhook'):
  target=s.get(name); state=fw.get(name)
  if not target or not state or state.get('next_try',0)>now: continue
  with connect() as c: rows=c.execute('SELECT * FROM audit_trail WHERE id>? ORDER BY id LIMIT ?',(int(state.get('cursor',0)),AT_BATCH)).fetchall()
  if not rows: continue
  entries=[_at_row(r,full=True) for r in rows]
  try:
   _at_deliver(name,target,entries,host)
   change=dict(cursor=entries[-1]['id'],last_ok=now,failures=0,last_error='',next_try=0,sent=int(state.get('sent',0))+len(entries)); out[name]=len(entries)
  except Exception as e:   # unreachable, refused, timed out: the place stays, the next try waits longer
   failures=int(state.get('failures',0))+1
   change=dict(failures=failures,last_error=_cut(str(e) or e.__class__.__name__,200),next_try=now+min(600,5*2**min(failures,7))); out[name]=change['last_error']
  with _AT_LOCK, connect() as c:   # merge: the owner may have changed the destination meanwhile
   c.execute('BEGIN IMMEDIATE'); cur=_at_meta(c,'audit_trail_forward',{})
   if cur.get(name) and _at_settings(c).get(name)==target: cur[name]=dict(cur[name],**change); _at_meta_set(c,'audit_trail_forward',cur)
 return out
def audit_trail_forward_test():
 """Admin (portal): send one test entry (not stored) to each destination now and say how it went."""
 with connect() as c: s=_at_settings(c)
 from hubstore.identity import ORIGIN
 host=urllib.parse.urlsplit(ORIGIN).hostname or '-'
 e=dict(id=0,at=round(time.time(),3),kind='change',outcome='ok',op='audit_trail_test',target='test',project='',key='web',key_label='Portal',person='Owner',user='',session='',
  agent='',computer='',address='',via='test',detail={'test':True},prev='',hash='')
 out={}
 for name in ('syslog','webhook'):
  if not s.get(name): continue
  try: _at_deliver(name,s[name],[e],host); out[name]='sent'
  except Exception as err: out[name]=_cut(str(err) or err.__class__.__name__,200)
 if not out: raise ValueError('No syslog server or webhook is set up')
 return out
def audit_trail_key_of(token):
 """The id of the key a presented token belongs to, even an expired or paused one ('' for a token the hub does not know): a refused call names
 the key it tried. Only the hash is compared, as token_auth does."""
 if not isinstance(token,str) or not token: return ''
 with connect() as c:
  r=c.execute('SELECT id FROM tokens WHERE hash=?',(hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
 return r[0] if r else ''
_at_import_legacy()   # last: an entry needs everything above
