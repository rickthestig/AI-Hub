"""Carry a conversation to another computer (docs/conversation-carry.md; client aihub-1.86.0 or newer does the carrying).

A handoff (hubstore/handoffs.py) moves a project's files to another computer, and since 1.70.0 the receiving computer carries on its own
latest conversation with the agent there. This lets a handoff also take the SENDING computer's conversation along, so the agent on the other
computer picks up the same conversation (Claude Code, Codex and OpenCode; other agents through their own export and import commands).

Off by default, because a transcript can hold anything the agent read: keys, files, other people's details. Three switches must all be on:
- the project: an owner turns it on in the project's Settings tab, Conversations (conversation_carry_set); off everywhere until then;
- the receiving computer: `modelswitch.py carry accept on` there makes a key pair and sends the hub only its public half
  (conversation_key_set); a computer without a key gets no conversation;
- the sending computer: `modelswitch.py send --with-conversation`, or "carry_conversations": "always" in its switch.json.

What the hub keeps and never sees:
- The client strips secrets before anything leaves the computer (the hub's own key formats and patterns, hubstore/redact.py, copied in the
  client, and the values of the project's secrets that computer holds), then compresses and encrypts the transcript for the receiving
  computer's public key (X25519; one copy of the content key per receiving client of that computer). The hub stores only that sealed
  content, its size and SHA-256, the agent's name, and which keys it is for: it cannot open it, and neither can a copy of the database.
- Only the client that claimed the handoff, and only one the content was sealed for, may fetch it, once: the hub then deletes the content
  and keeps the record (who sent it to whom, when, how big, fetched when). Content not fetched goes when the handoff is superseded,
  cancelled or expires, and after CC_HOURS in any case; the records go after the prompts retention time (hubstore/holds.py).
- On a hub for more than one person a conversation only travels between keys of one person (or the hub account's own keys), whatever the
  inbox rules allow for the handoff itself.
- Sending, fetching, withdrawing and the project setting are in the audit trail; the content never is (its argument is named content).

New tables only (conv_carry_rules, conv_carry_keys, conv_carry); plain SQL for SQLite and PostgreSQL.
"""
import base64, hashlib, json, re, time
from hubstore.db import connect
from hubstore.fips import enforced, refuse
from hubstore.formats import _cut, _pc
from hubstore.lookups import _key_person, _label, _pc_clients, _pc_name
from hubstore.settings import HANDOFF_DAYS

CC_MAX=24<<20                 # sealed content at most (bytes, after compression and encryption)
CC_HOURS=72.0                 # content not fetched after this long is deleted, whatever the handoff's state
CC_KEY_RE=re.compile(r'[A-Za-z0-9_-]{43}=?')   # an X25519 public key, 32 bytes in URL-safe base64
CC_AGENT_RE=re.compile(r'[A-Za-z0-9._-]{1,64}')
CC_REFUSED='Conversations are not carried between computers while the hub runs in FIPS mode: they are sealed with X25519, which is not approved'
CC_HEX=re.compile(r'[0-9a-f]{64}')
CC_FORMATS=('aihub-carry-v1',)
CC_META_KEYS=('format','agent','kind','lines','bytes','redacted','dropped','client')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS conv_carry_rules(project TEXT PRIMARY KEY,allowed INTEGER NOT NULL DEFAULT 0,by TEXT NOT NULL DEFAULT '',at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS conv_carry_keys(device TEXT PRIMARY KEY REFERENCES tokens(id) ON DELETE CASCADE,public TEXT NOT NULL,set_at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS conv_carry(handoff TEXT PRIMARY KEY,project TEXT NOT NULL,sender TEXT NOT NULL,agent TEXT NOT NULL,
  recipients TEXT NOT NULL DEFAULT '[]',wrapped TEXT NOT NULL DEFAULT '{}',content TEXT,size INTEGER NOT NULL DEFAULT 0,sha256 TEXT NOT NULL DEFAULT '',
  meta TEXT NOT NULL DEFAULT '{}',made REAL NOT NULL,state TEXT NOT NULL DEFAULT 'waiting',fetched REAL,fetched_by TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS conv_carry_state ON conv_carry(state,made);
 ''')

def _cc_allowed(c,project_id):
 r=c.execute('SELECT allowed FROM conv_carry_rules WHERE project=?',(project_id,)).fetchone()
 return bool(r and r['allowed'])
def _cc_tidy(c,now):
 """Delete content nobody may fetch any more (handoff gone, superseded, cancelled or expired, or older than CC_HOURS), and forget records
 after the prompts retention time."""
 from hubstore.holds import rt_days
 rows=c.execute("SELECT v.handoff,v.made,h.status,h.created FROM conv_carry v LEFT JOIN handoffs h ON h.id=v.handoff WHERE v.state='waiting'").fetchall()
 for r in rows:
  status=r['status']
  if status=='pending' and r['created'] is not None and r['created']<now-HANDOFF_DAYS*86400: status='expired'
  if status is None or status in ('superseded','cancelled','expired') or r['made']<now-CC_HOURS*3600:
   why='expired' if status in (None,'expired','pending','claimed') else status
   c.execute("UPDATE conv_carry SET content=NULL,state=? WHERE handoff=? AND state='waiting'",(why,r['handoff']))
 c.execute('DELETE FROM conv_carry WHERE made<?',(now-rt_days(c,'prompts')*86400,))
def _cc_person(c,key):
 return _key_person(c,key)
def _cc_recipients(c,handoff):
 """The client keys a handoff's conversation may be sealed for, with their public keys: the one client it is addressed to, or each client
 of the computer it is addressed to that published a key. [] when it is addressed to whichever computer takes it."""
 to=handoff['to_device']
 if not to: return []
 ids=[r['id'] for r in _pc_clients(c,to)] if to.startswith('pc-') else [to]
 out=[]
 for d in ids:
  k=c.execute('SELECT public FROM conv_carry_keys WHERE device=?',(d,)).fetchone()
  if k: out.append(dict(device=d,label=_label(c,d),public=k['public']))
 return out
def _cc_handoff(c,handoff_id):
 if not isinstance(handoff_id,str) or not handoff_id or len(handoff_id)>64: raise ValueError('handoff_id is the id of a handoff')
 return c.execute('SELECT * FROM handoffs WHERE id=?',(handoff_id,)).fetchone()
def _cc_why_not(c,h,device_id):
 """'' when this key may send a conversation with handoff h, else why not (plain words for the person at the sending computer)."""
 if not h or h['from_device']!=device_id: return 'No such handoff from this computer'
 if h['status']!='pending' or h['created']<time.time()-HANDOFF_DAYS*86400: return 'That handoff is no longer waiting, so nothing can go with it'
 if not _cc_allowed(c,h['project']): return "The project's owner has not turned on carrying conversations for this project (project Settings, Conversations)"
 if not h['to_device']: return 'A conversation only goes to a named computer: hand off with --to THE_COMPUTER'
 return ''

def conversation_key_set(device_id,public: str=''):
 """Device (the computer's own key): publish this client's X25519 public key, so handoffs to it may carry a sealed conversation; '' takes it
 away (the client turned accepting off). The private half never leaves the computer. `modelswitch.py carry accept on|off` calls it."""
 if not device_id or device_id=='web' or device_id.startswith(('ps_','oc_')): raise ValueError('conversation_key_set is for a computer key')
 if not isinstance(public,str) or (public and not CC_KEY_RE.fullmatch(public)): raise ValueError('public is an X25519 public key in URL-safe base64 (43 characters)')
 if public and len(base64.urlsafe_b64decode(public.rstrip('=')+'='))!=32: raise ValueError('public is 32 bytes')
 if public: refuse(CC_REFUSED)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM tokens WHERE id=?',(device_id,)).fetchone(): raise ValueError('Device not found')
  c.execute('DELETE FROM conv_carry_keys WHERE device=?',(device_id,))
  if public: c.execute('INSERT INTO conv_carry_keys(device,public,set_at) VALUES(?,?,?)',(device_id,public.rstrip('='),time.time()))
 return {'accepting':bool(public)}

def handoff_conversation_keys(device_id,handoff_id: str):
 """Device (the sender of a pending handoff): whether a conversation may go with it, and if so the public keys to seal it for. allowed is
 false with why when the project setting is off, the handoff names no computer, or no client there accepts conversations; recipients
 lists {device, label, public} for each client of the receiving computer that published a key and belongs to the same person."""
 with connect() as c:
  h=_cc_handoff(c,handoff_id)
  why=_cc_why_not(c,h,device_id) or (CC_REFUSED if enforced() else '')
  if why: return dict(allowed=False,why=why,recipients=[])
  me=_cc_person(c,device_id)
  rec=[r for r in _cc_recipients(c,h) if _cc_person(c,r['device'])==me]
  if not rec:
   name=h['to_device']
   if name.startswith('pc-'): name=_pc_name(_pc_clients(c,name),name)
   else: name=_label(c,name)
   return dict(allowed=False,why=f'{name} does not accept conversations: run `modelswitch.py carry accept on` there first',recipients=[])
  return dict(allowed=True,why='',recipients=rec,max_bytes=CC_MAX)

def _cc_meta(meta,agent):
 if not isinstance(meta,dict): raise ValueError('meta is an object')
 out={}
 for k in CC_META_KEYS:
  v=meta.get(k)
  if v is None: continue
  if isinstance(v,bool) or isinstance(v,(int,float)): out[k]=v if not isinstance(v,float) or v==v else 0
  elif isinstance(v,str): out[k]=_cut(' '.join(v.split()),80)
  elif isinstance(v,dict) and k=='redacted': out[k]={_cut(str(a),40):int(b) for a,b in list(v.items())[:20] if isinstance(b,int) and not isinstance(b,bool)}
 if out.get('format') not in CC_FORMATS: raise ValueError('meta.format is '+' or '.join(CC_FORMATS))
 out['agent']=agent
 return out
def handoff_conversation_put(device_id,handoff_id: str,agent: str,wrapped: dict,content: str,sha256: str,meta: dict):
 """Device (the sender of a pending handoff): attach the sealed conversation. wrapped: {client key id: its sealed copy of the content key}
 for keys handoff_conversation_keys listed; content: the sealed, compressed transcript in base64 (at most CC_MAX bytes once decoded);
 sha256: of those bytes; meta: {format, kind, lines, bytes, redacted: {kind: count}, dropped, client} (no text of the conversation). A
 newer one replaces the one before for the same handoff. Refused when the project setting is off or the handoff is no longer waiting."""
 if not isinstance(agent,str) or not CC_AGENT_RE.fullmatch(agent): raise ValueError('agent is a short name such as claude')
 if not isinstance(content,str) or not content: raise ValueError('content is the sealed conversation in base64')
 if not isinstance(sha256,str) or not CC_HEX.fullmatch(sha256): raise ValueError('sha256 is 64 hex digits')
 if len(content)>CC_MAX*4//3+8: raise ValueError(f'The conversation is too big to carry (at most {CC_MAX>>20} MiB once sealed)')
 try: raw=base64.b64decode(content,validate=True)
 except Exception: raise ValueError('content is base64')
 if len(raw)>CC_MAX: raise ValueError(f'The conversation is too big to carry (at most {CC_MAX>>20} MiB once sealed)')
 if hashlib.sha256(raw).hexdigest()!=sha256: raise ValueError('content does not match sha256')
 if not isinstance(wrapped,dict) or not wrapped or len(wrapped)>20: raise ValueError('wrapped is {client key id: sealed content key}')
 for k,v in wrapped.items():
  if not isinstance(k,str) or not isinstance(v,str) or len(v)>400: raise ValueError('wrapped is {client key id: sealed content key}')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _cc_tidy(c,now)
  h=_cc_handoff(c,handoff_id)
  why=_cc_why_not(c,h,device_id)
  if why: raise ValueError(why)
  me=_cc_person(c,device_id)
  known={r['device']:r for r in _cc_recipients(c,h) if _cc_person(c,r['device'])==me}
  odd=[k for k in wrapped if k not in known]
  if odd: raise ValueError('The conversation is sealed for keys that may not have it (ask handoff_conversation_keys again): '+', '.join(sorted(odd))[:200])
  clean=_cc_meta(meta,agent)
  c.execute('DELETE FROM conv_carry WHERE handoff=?',(handoff_id,))
  c.execute('INSERT INTO conv_carry(handoff,project,sender,agent,recipients,wrapped,content,size,sha256,meta,made,state) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
            (handoff_id,h['project'],device_id,agent,json.dumps(sorted(wrapped)),json.dumps(wrapped),content,len(raw),sha256,json.dumps(clean),now,'waiting'))
  labels=[known[k]['label'] for k in sorted(wrapped)]
 return dict(saved=True,size=len(raw),recipients=labels,expires=now+CC_HOURS*3600)

def handoff_conversation_get(device_id,handoff_id: str):
 """Device (the client that claimed the handoff): fetch the conversation sealed for it, once. Returns agent, wrapped (this key's sealed
 content key), content, sha256 and meta; the hub then deletes the content. Refused before the handoff is claimed by this key, to a key it
 was not sealed for, and once fetched, withdrawn or expired."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _cc_tidy(c,now)
  h=_cc_handoff(c,handoff_id)
  if not h or h['status']!='claimed' or h['claimed_by']!=device_id: raise ValueError('Claim the handoff first: only the client that took it fetches its conversation')
  r=c.execute('SELECT * FROM conv_carry WHERE handoff=?',(handoff_id,)).fetchone()
  if not r: raise ValueError('No conversation came with that handoff')
  if r['state']!='waiting' or not r['content']: raise ValueError(f"That conversation can no longer be fetched ({r['state']})")
  wrapped=json.loads(r['wrapped'] or '{}')
  if device_id not in wrapped: raise ValueError('That conversation was sealed for another client of this computer')
  if _cc_person(c,device_id)!=_cc_person(c,r['sender']): raise ValueError('That conversation belongs to another person')
  out=dict(handoff=handoff_id,project=r['project'],agent=r['agent'],wrapped=wrapped[device_id],content=r['content'],sha256=r['sha256'],
           meta=json.loads(r['meta'] or '{}'),sender=_label(c,r['sender']),size=r['size'])
  c.execute("UPDATE conv_carry SET content=NULL,state='fetched',fetched=?,fetched_by=? WHERE handoff=?",(now,device_id,handoff_id))
 return out

def _cc_brief(c,r):
 rec=json.loads(r['recipients'] or '[]')
 return dict(handoff=r['handoff'],project=r['project'],agent=r['agent'],size=r['size'],state=r['state'],made=r['made'],fetched=r['fetched'],
             sender=r['sender'],sender_label=_label(c,r['sender']),recipients=[dict(device=d,label=_label(c,d)) for d in rec],
             fetched_by_label=_label(c,r['fetched_by']) if r['fetched_by'] else '',meta=json.loads(r['meta'] or '{}'))
def handoff_conversation_brief(c,handoff_id):
 """For hubstore/handoffs.py: what came with a handoff (no content), or None."""
 try: r=c.execute('SELECT handoff,project,agent,size,state,made,fetched,sender,recipients,fetched_by,meta FROM conv_carry WHERE handoff=?',(handoff_id,)).fetchone()
 except Exception: return None
 if not r: return None
 b=_cc_brief(c,r)
 return dict(agent=b['agent'],size=b['size'],state=b['state'],made=b['made'],fetched=b['fetched'],recipients=[x['label'] for x in b['recipients']])

def conversation_carry_get(project_id: str=''):
 """Admin (portal): whether projects let conversations travel with handoffs (projects: those turned on, or the one asked about, with who
 turned it on and when), the clients that accept conversations (keys), and the recent conversations sent (recent, newest first, without
 content: agent, size, state waiting/fetched/expired/superseded/cancelled/withdrawn, from and to)."""
 if not isinstance(project_id,str): raise ValueError('project_id is a project id')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _cc_tidy(c,now)
  rules={r['project']:r for r in c.execute('SELECT * FROM conv_carry_rules').fetchall()}
  names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects').fetchall()}
  if project_id and project_id not in names: raise ValueError('Project not found')
  ids=[project_id] if project_id else sorted((p for p,r in rules.items() if r['allowed'] and p in names),key=lambda p:names[p].lower())
  projects=[dict(project=p,name=names[p],allowed=bool(rules.get(p) and rules[p]['allowed']),by=rules[p]['by'] if p in rules else '',at=rules[p]['at'] if p in rules else None) for p in ids]
  keys=[]
  for r in c.execute('SELECT k.device,k.set_at,t.label,t.fingerprint,t.info,t.last_seen FROM conv_carry_keys k JOIN tokens t ON t.id=k.device ORDER BY t.label').fetchall():
   pc=_pc(r['fingerprint']) if r['fingerprint'] else ''
   keys.append(dict(device=r['device'],label=r['label'],computer=pc,set_at=r['set_at']))
  sql='SELECT * FROM conv_carry'+(' WHERE project=?' if project_id else '')+' ORDER BY made DESC LIMIT 30'
  recent=[_cc_brief(c,r) for r in c.execute(sql,(project_id,) if project_id else ()).fetchall()]
  for x in recent: x['project_name']=names.get(x['project'],x['project'])
 return dict(projects=projects,keys=keys,recent=recent,max_bytes=CC_MAX,hours=CC_HOURS)

def conversation_carry_set(project_id: str,allowed: bool):
 """Admin (portal, owners): let this project's handoffs carry the sending computer's conversation (true) or not (false, the default).
 Turning it off deletes every conversation of the project still waiting to be fetched. Who changed it is in the audit trail."""
 if not isinstance(project_id,str) or not project_id: raise ValueError('project_id is a project id')
 if not isinstance(allowed,bool): raise ValueError('allowed is true or false')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): raise ValueError('Project not found')
  c.execute('DELETE FROM conv_carry_rules WHERE project=?',(project_id,))
  c.execute('INSERT INTO conv_carry_rules(project,allowed,by,at) VALUES(?,?,?,?)',(project_id,1 if allowed else 0,'portal',now))
  gone=0
  if not allowed:
   gone=c.execute("UPDATE conv_carry SET content=NULL,state='withdrawn' WHERE project=? AND state='waiting'",(project_id,)).rowcount
 return dict(project=project_id,allowed=allowed,withdrawn=gone)

def conversation_carry_withdraw(handoff_id: str):
 """Admin (portal): delete a conversation still waiting to be fetched (the handoff itself stays)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute("UPDATE conv_carry SET content=NULL,state='withdrawn' WHERE handoff=? AND state='waiting'",(handoff_id,)).rowcount!=1: raise ValueError('No conversation is waiting with that handoff')
 return {'withdrawn':True}
