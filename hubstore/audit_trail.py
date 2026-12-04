"""The audit trail (hub 1.40.0): one record of every change made on the hub and every call it refused, with who made it.

Each entry names the person, the key (its label as it was then), the agent and its session where the caller sent one, the computer behind a
computer's key, the network address the request came from, what was done to what, and whether it went through, was refused or failed. The
web side (hubweb/audit_web.py) decides what to record: every change from the portal, a key or a connected app, every refused call where a key
or password was presented, sign-ins, and, when the owner turns it on, reads by keys. Routine check-ins (a computer asking for work every few
seconds) are left out unless refused. Nothing secret is stored: no keys, passwords, codes, file contents, memory text or prompts.

Entries are chained: each one carries the SHA-256 of the one before it together with its own fields, so changing, removing or reordering an
entry breaks the chain from there on and audit_trail_verify says where. Entries older than the kept days (or past the kept count) are removed
oldest first; the last removed entry's hash stays as the anchor the remaining chain starts from. Someone who can rewrite the database file
could rebuild the whole chain, so copies sent elsewhere (a syslog server or a webhook, below) are the record they cannot reach.

Settings live in meta 'audit_trail' and only the owner (the portal) reads or changes them:
  reads       'auto' (off on a hub for one person, on with more than one person), 'on' or 'off': whether reads by keys are recorded too
  keep_days   how long entries are kept (1 to 3650, default 365)
  max_rows    the most entries kept (10000 to 5000000, default 500000)
  syslog      {host, port, protocol udp or tcp}: each new entry is sent as one RFC 5424 line
  webhook     {url (https), header 'Name: value' (optional, for example a SIEM's token)}: new entries are posted as JSON in batches
Forwarding starts from the entries recorded after it is set up (Export covers the earlier ones) and keeps its own place per destination.

The older portal audit log (the audit table, audit_list) stays as it was, for older portal pages and a rollback; its lines are copied into
the trail once, when the trail is first created."""
import csv, hashlib, io, ipaddress, json, re, socket, threading, time, urllib.error, urllib.parse, urllib.request
from hubstore.db import connect
from hubstore.formats import _cut, _info, _pc
from hubstore.holders import _key_label, _person_of
from hubstore.holds import HELD_PROJECTS, HELD_USERS
from hubstore.lookups import _multi_user

AT_DEFAULTS=dict(reads='auto',keep_days=365,max_rows=500000)
AT_READS=('auto','on','off')
AT_OUTCOMES=('ok','refused','failed')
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
 c.execute('CREATE INDEX IF NOT EXISTS audit_trail_at ON audit_trail(at)')
 c.execute('CREATE INDEX IF NOT EXISTS audit_trail_key ON audit_trail(key,id)')
 c.execute('CREATE INDEX IF NOT EXISTS audit_trail_project ON audit_trail(project,id)')

def _at_meta(c,name,default=None):
 r=c.execute('SELECT value FROM meta WHERE key=?',(name,)).fetchone()
 try: v=json.loads(r[0]) if r else default
 except ValueError: v=default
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
 a=_at_meta(c,'audit_trail_anchor',{})
 return int(a.get('id',0)),str(a.get('hash',''))
def _at_who(c,key):
 """key_label, person, user id, computer and agent of a key, as they are now (an entry keeps them as they were)."""
 if key=='web': return dict(key_label='Portal',person='Owner',user='',computer='',agent='')
 if not key: return dict(key_label='',person='',user='',computer='',agent='')
 r=c.execute('SELECT label,fingerprint,info FROM tokens WHERE id=?',(key,)).fetchone()
 if not r: return dict(key_label='Removed key',person='',user='',computer='',agent='')
 user,name=_person_of(c,key); info=_info(r['info'])
 computer=info.get('hostname') or _pc(r['fingerprint'] or '')
 return dict(key_label=_key_label(c,key),person=name or 'Owner',user=user or '',computer=str(computer)[:120],agent=str(info.get('agent',''))[:60])
def _at_insert(c,fields):
 """Add one entry inside the caller's transaction (BEGIN IMMEDIATE, so two writers never chain onto the same entry)."""
 last_id,last_hash=_at_head(c)
 row=dict(fields,id=last_id+1)
 row['hash']=_at_hash(last_hash,row); row['prev']=last_hash
 c.execute('INSERT INTO audit_trail(id,at,kind,outcome,op,target,project,key,key_label,person,user,session,agent,computer,address,via,detail,prev,hash) VALUES(:id,:at,:kind,:outcome,:op,:target,:project,:key,:key_label,:person,:user,:session,:agent,:computer,:address,:via,:detail,:prev,:hash)',row)
 return row
def audit_trail_record(op,outcome='ok',kind='change',key='',target='',project='',session='',agent='',address='',via='',detail=None,key_label='',at=None):
 """Record one entry and return its id. key: the authenticated key ('web' for the portal, '' when no known key was presented, with key_label
 saying what was: 'Unknown key'). detail: a small dict of what was done, already free of secrets (hubweb/audit_web.py builds it)."""
 if outcome not in AT_OUTCOMES: raise ValueError('outcome must be ok, refused or failed')
 if kind not in AT_KINDS: raise ValueError('kind must be change, read or sign-in')
 text=json.dumps(detail,sort_keys=True,ensure_ascii=False,default=str) if detail else ''
 raw=text; limit=AT_DETAIL-40
 while len(text)>AT_DETAIL:   # quotes inside the cut text are escaped again, so shrink it until the whole fits
  text=json.dumps({'cut':_cut(raw,limit)},ensure_ascii=False); limit=limit*3//4
 with _AT_LOCK, connect() as c:
  c.execute('BEGIN IMMEDIATE')
  who=_at_who(c,key)
  if key_label: who['key_label']=key_label
  fields=dict(at=round(time.time() if at is None else float(at),3),kind=kind,outcome=outcome,op=_at_text(op,80),target=_at_text(target),project=_at_text(project,80),
   key=_at_text(key,80),session=_at_text(session,120),address=_at_text(address,80),via=_at_text(via,20),detail=text,
   **{k:_at_text(v,120) for k,v in who.items() if k!='agent'},agent=_at_text(agent or who['agent'],60))
  return _at_insert(c,fields)['id']
def _at_import_legacy():
 """Copy the older portal audit log into the trail once, oldest first, so the trail starts with everything the hub already knew."""
 with _AT_LOCK, connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute("SELECT 1 FROM meta WHERE key='audit_trail_imported'").fetchone(): return 0
  rows=c.execute('SELECT at,actor,operation,target FROM audit ORDER BY id').fetchall()
  for r in rows:
   actor=r['actor'] or 'web'
   _at_insert(c,dict(at=round(float(r['at'] or 0),3),kind='change',outcome='ok',op=_at_text(r['operation'],80),target=_at_text(r['target']),project='',
    key='web' if actor=='web' else '',key_label='Portal' if actor=='web' else _at_text(actor,120),person='Owner' if actor=='web' else '',user='',session='',agent='',
    computer='',address='',via='earlier log',detail=''))
  _at_meta_set(c,'audit_trail_imported',{'at':time.time(),'rows':len(rows)})
  return len(rows)
_at_import_legacy()

# ---- settings -----------------------------------------------------------------------------------------------------------------------------
HOST_RE=re.compile(r'[A-Za-z0-9.-]{1,253}|\[[0-9A-Fa-f:.]{2,45}\]|[0-9A-Fa-f:.]{2,45}')
HEADER_NAME_RE=re.compile(r'[A-Za-z0-9-]{1,64}')
def _at_settings(c):
 s=dict(AT_DEFAULTS); s.update({k:v for k,v in _at_meta(c,'audit_trail',{}).items() if k in ('reads','keep_days','max_rows','syslog','webhook')})
 return s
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
  out['webhook']=dict(url=_at_url_shown(w['url']),header=(name.strip()+': …'+value.strip()[-4:]) if value.strip() else '')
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
  recent=c.execute('SELECT key_label,op FROM audit_trail ORDER BY id DESC LIMIT 20000').fetchall()
 return dict(settings=_at_public(s),reads_now=s['reads']=='on' or (s['reads']=='auto' and multi),multi=multi,entries=n,oldest=oldest,
  head=dict(id=head_id,hash=head_hash),forward={k:{f:v for f,v in (fw.get(k) or {}).items() if f in ('cursor','last_ok','last_error','failures','sent')} for k in ('syslog','webhook') if s.get(k)},
  who=sorted({r[0] for r in recent if r[0]})[:200],ops=sorted({r[1] for r in recent if r[1]})[:300])
def _at_syslog(v):
 if not isinstance(v,dict): raise ValueError('syslog must be {host, port, protocol}')
 host=v.get('host'); port=v.get('port',514); proto=v.get('protocol','udp')
 if not isinstance(host,str) or not HOST_RE.fullmatch(host.strip()): raise ValueError('syslog host must be a host name or an IP address')
 if isinstance(port,bool) or not isinstance(port,int) or not 1<=port<=65535: raise ValueError('syslog port must be a whole number from 1 to 65535')
 if proto not in ('udp','tcp'): raise ValueError('syslog protocol must be udp or tcp')
 return dict(host=host.strip().strip('[]'),port=port,protocol=proto)
def _at_webhook(v,old):
 if not isinstance(v,dict): raise ValueError('webhook must be {url, header}')
 url=v.get('url'); url=url.strip() if isinstance(url,str) else ''
 p=urllib.parse.urlsplit(url)
 try: p.port
 except ValueError: raise ValueError('webhook: the port is not a number')
 if not url or len(url)>1000 or any(ch.isspace() or ord(ch)<32 for ch in url) or p.scheme!='https' or not p.hostname or p.username or p.password:
  raise ValueError('webhook: the address must start with https:// and hold no user name or password (put a token in the header instead)')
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
 syslog: {host, port, protocol udp or tcp}, or false to stop. webhook: {url, header}, or false to stop; the same url with no header keeps the
 saved header. A destination starts with the entries recorded from now on."""
 with _AT_LOCK, connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_at_settings(c); fw=_at_meta(c,'audit_trail_forward',{}); head_id=_at_head(c)[0]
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
  _at_meta_set(c,'audit_trail',{k:s[k] for k in ('reads','keep_days','max_rows','syslog','webhook') if s.get(k) is not None})
  _at_meta_set(c,'audit_trail_forward',fw)
 return audit_trail_settings()

# ---- reading, export and the chain check --------------------------------------------------------------------------------------------------
def _at_number(v,name):
 if v is None or v=='': return None
 if isinstance(v,bool) or not isinstance(v,(int,float)): raise ValueError(f'{name} must be a number')
 return v
def _at_where(q='',outcome='',kind='',who='',project='',op='',since=None,until=None,before_id=None,after_id=None):
 where=[]; args=[]
 for name,value in (('q',q),('who',who),('project',project),('op',op)):
  if not isinstance(value,str) or len(value)>200: raise ValueError(f'{name} must be text of at most 200 characters')
 if outcome:
  if outcome not in AT_OUTCOMES: raise ValueError('outcome must be ok, refused or failed')
  where.append('outcome=?'); args.append(outcome)
 if kind:
  if kind not in AT_KINDS: raise ValueError('kind must be change, read or sign-in')
  where.append('kind=?'); args.append(kind)
 like=lambda s:'%'+s.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
 if who.strip(): where.append("(key=? OR key_label LIKE ? ESCAPE '\\' OR person LIKE ? ESCAPE '\\' OR session=? OR address=?)"); args+= [who.strip(),like(who.strip()),like(who.strip()),who.strip(),who.strip()]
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
 if full: out['prev']=r['prev']; out['hash']=r['hash']
 else: out['hash']=r['hash'][:12]
 return out
def audit_trail_list(q='',outcome='',kind='',who='',project='',op='',since=None,until=None,before_id=None,after_id=None,limit=100):
 """Admin (portal): entries matching the filters, newest first (oldest first with after_id, for the live feed). q searches every text field;
 who matches a key id, a key's or person's name (part of it), a session or an address. since and until are Unix times. Page back with before_id
 (the smallest id shown); `more` says there are older matches."""
 if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=AT_PAGE: raise ValueError(f'limit must be a whole number from 1 to {AT_PAGE}')
 where,args=_at_where(q,outcome,kind,who,project,op,since,until,before_id,after_id)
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
def audit_trail_export(format='csv',q='',outcome='',kind='',who='',project='',op='',since=None,until=None,limit=AT_EXPORT):
 """Admin (portal): the matching entries as a CSV or JSON file (oldest first, at most 50000; `truncated` says there were more: narrow the
 dates). Each entry carries its hash and the one before it, so the file can be checked against the chain. Exporting is itself recorded."""
 if format not in ('csv','json'): raise ValueError('format must be csv or json')
 if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=AT_EXPORT: raise ValueError(f'limit must be a whole number from 1 to {AT_EXPORT}')
 where,args=_at_where(q,outcome,kind,who,project,op,since,until)
 with connect() as c:
  rows=c.execute(f'SELECT * FROM (SELECT * FROM audit_trail{where} ORDER BY id DESC LIMIT ?) ORDER BY id',(*args,limit+1)).fetchall()
  head_id,head_hash=_at_head(c)
 truncated=len(rows)>limit; rows=rows[-limit:] if truncated else rows
 entries=[_at_row(r,full=True) for r in rows]
 stamp=time.strftime('%Y%m%d-%H%M%S',time.gmtime())
 if format=='json':
  content=json.dumps(dict(exported=_at_iso(time.time()),head=dict(id=head_id,hash=head_hash),truncated=truncated,
   filters={k:v for k,v in dict(q=q,outcome=outcome,kind=kind,who=who,project=project,op=op,since=since,until=until).items() if v not in ('',None)},
   entries=[dict(e,time=_at_iso(e['at'])) for e in entries]),ensure_ascii=False,indent=1)
 else:
  buf=io.StringIO(); w=csv.writer(buf)
  cols=['id','time','outcome','kind','op','target','project','person','key_label','key','session','agent','computer','address','via','detail','prev','hash']
  w.writerow(cols)
  for e in entries:
   w.writerow([_at_csv_cell(x) for x in (e['id'],_at_iso(e['at']),e['outcome'],e['kind'],e['op'],e['target'],e['project'],e['person'],e['key_label'],e['key'],
    e['session'],e['agent'],e['computer'],e['address'],e['via'],json.dumps(e['detail'],ensure_ascii=False,sort_keys=True) if e['detail'] else '',e['prev'],e['hash'])])
  content=buf.getvalue()
 return dict(filename=f'audit-trail-{stamp}.{format}',mime='text/csv' if format=='csv' else 'application/json',content=content,count=len(entries),truncated=truncated)
def audit_trail_verify():
 """Admin (portal): check the whole chain. ok, how many entries were checked, the newest entry's id and hash (copy it somewhere else: a later
 check that does not reach it again shows the trail was rewritten), and the first entry where the chain breaks, if any."""
 with connect() as c:
  anchor=_at_meta(c,'audit_trail_anchor',{})
  prev=str(anchor.get('hash','')); expect=int(anchor.get('id',0))+1
  checked=0; last=None; after=0
  while True:
   rows=c.execute('SELECT * FROM audit_trail WHERE id>? ORDER BY id LIMIT 5000',(after,)).fetchall()
   if not rows: break
   for r in rows:
    if expect is not None and r['id']!=expect: return dict(ok=False,checked=checked,problem=dict(id=r['id'],why=f'entry {expect} is missing'),anchor=anchor or None,head=_at_head_view(last))
    if r['prev']!=prev: return dict(ok=False,checked=checked,problem=dict(id=r['id'],why='it does not follow the entry before it (an entry was removed or changed)'),anchor=anchor or None,head=_at_head_view(last))
    if _at_hash(prev,r)!=r['hash']: return dict(ok=False,checked=checked,problem=dict(id=r['id'],why='its fields do not match its hash (it was changed)'),anchor=anchor or None,head=_at_head_view(last))
    prev=r['hash']; expect=r['id']+1; checked+=1; last=r
   after=rows[-1]['id']
 return dict(ok=True,checked=checked,anchor=anchor or None,head=_at_head_view(last) or (dict(id=int(anchor.get('id',0)),hash=prev,at=None) if anchor else None))
def _at_head_view(r): return dict(id=r['id'],hash=r['hash'],at=r['at']) if r else None
def audit_trail_prune(now=None):
 """Remove entries older than the kept days, and the oldest past the kept count. The newest removed entry becomes the anchor the chain check
 starts from. Run by the background audit thread; returns how many went."""
 now=time.time() if now is None else now
 with _AT_LOCK, connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_at_settings(c)
  cut=c.execute('SELECT MAX(id) FROM audit_trail WHERE at<?',(now-s['keep_days']*86400,)).fetchone()[0] or 0
  over=c.execute('SELECT id FROM audit_trail ORDER BY id DESC LIMIT 1 OFFSET ?',(s['max_rows'],)).fetchone()
  if over: cut=max(cut,over[0])
  # 1.55.0: a legal hold keeps its project's and its person's entries, and the chain is one line, so nothing from the oldest of them on goes
  if cut and c.execute('SELECT 1 FROM legal_holds WHERE ended IS NULL LIMIT 1').fetchone():
   held=c.execute(f'SELECT MIN(id) FROM audit_trail WHERE id<=? AND (project IN {HELD_PROJECTS} OR user IN {HELD_USERS})',(cut,)).fetchone()[0]
   if held: cut=held-1
  if not cut: return 0
  last=c.execute('SELECT id,hash,at FROM audit_trail WHERE id<=? ORDER BY id DESC LIMIT 1',(cut,)).fetchone()
  gone=c.execute('DELETE FROM audit_trail WHERE id<=?',(cut,)).rowcount
  if last: _at_meta_set(c,'audit_trail_anchor',dict(id=last['id'],hash=last['hash'],at=last['at'],pruned=int(_at_meta(c,'audit_trail_anchor',{}).get('pruned',0))+gone))
  return gone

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
def _at_send_syslog(target,lines):
 """Send the lines; raises OSError when the server cannot be reached (the tests replace this)."""
 family=socket.AF_INET6 if ':' in target['host'] else socket.AF_INET
 try: ipaddress.ip_address(target['host'])
 except ValueError: family=socket.AF_UNSPEC
 info=socket.getaddrinfo(target['host'],target['port'],family,socket.SOCK_DGRAM if target['protocol']=='udp' else socket.SOCK_STREAM)[0]
 with socket.socket(info[0],info[1]) as s:
  s.settimeout(AT_TIMEOUT); s.connect(info[4])
  for line in lines:
   if target['protocol']=='udp': s.send(line)
   else: s.sendall(str(len(line)).encode()+b' '+line)   # octet counting (RFC 6587)
def _at_post(url,data,headers):
 """POST and return the HTTP status (the tests replace this)."""
 request=urllib.request.Request(url,data=data,headers={**headers,'Content-Type':'application/json','User-Agent':'AI-Hub-audit'},method='POST')
 try:
  with _AT_OPENER.open(request,timeout=AT_TIMEOUT) as response: return response.status
 except urllib.error.HTTPError as e: return e.code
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
