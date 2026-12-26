"""Handoffs: continue a project on another computer."""
import secrets, time
from hubstore.db import connect
from hubstore.formats import _cut, _info, _pc
from hubstore.holds import HELD_KEYS, HELD_PROJECTS, rt_days
from hubstore.inbox import _inbox_allows, _inbox_check
from hubstore.lookups import _client, _label, _pc_clients, _pc_name, project
from hubstore.notify_events import alert_handoff
from hubstore.planted_marks import planted_caution, planted_ready
from hubstore.secret_checks import secret_gate, with_secrets
from hubstore.settings import HANDOFF_DAYS, NAME_RE

def _handoff(c,r):
 d=dict(r); d['from_label']='Web portal' if d['from_device']=='web' else _label(c,d['from_device'])
 if d['status']=='pending' and d['created']<time.time()-HANDOFF_DAYS*86400: d['status']='expired'
 if d['to_device'].startswith('pc-'):
  rows=_pc_clients(c,d['to_device']); d['to_label']=_pc_name(rows,d['to_device'])+(f' (computer, {len(rows)} clients)' if len(rows)!=1 else ' (computer)')
 else: d['to_label']=_label(c,d['to_device']) if d['to_device'] else 'any device'
 d['claimed_label']=_label(c,d['claimed_by']) if d['claimed_by'] else ''
 # What the receiving side did with it, oldest first: shown / declined / opened / failed, with the client that reported it.
 d['reports']=[dict(at=x['at'],device=x['device'],label=_label(c,x['device']),state=x['state'],detail=x['detail'])
  for x in c.execute('SELECT * FROM handoff_reports WHERE handoff=? ORDER BY at',(d['id'],)).fetchall()]
 d['progress']=d['reports'][-1]['state'] if d['reports'] else ''
 from hubstore.conversation_carry import handoff_conversation_brief
 d['conversation']=handoff_conversation_brief(c,d['id'])   # what came with it (no content): docs/conversation-carry.md
 name=c.execute('SELECT name FROM projects WHERE id=?',(d['project'],)).fetchone(); d['project_name']=name[0] if name else d['project']
 if d['note'] and d['status'] in ('pending','claimed'):   # 1.234.0: signs of planted instructions in the note (hubstore/planted_marks.py)
  caution=planted_caution(c,[('',d['note'])],'handoff')
  if caution: d['caution']=caution
 return d
def _own_pc(c,device_id):
 r=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(device_id,)).fetchone()
 return _pc(r[0]) if r else ''
def _handoff_target(c,to,device_id):
 """Resolve `to`: a client key id, a computer id (pc-…), a client name, or a computer's hostname. A computer target is stored as its pc id and
 reaches every client enrolled under that signature. Several keys with one name are fine when they are all clients of one computer."""
 to=to.strip()
 if not to: return ''
 if c.execute('SELECT 1 FROM tokens WHERE id=?',(to,)).fetchone(): target=to
 elif to.lower().startswith('pc-') and _pc_clients(c,to.lower()): target=to.lower()
 else:
  rows=c.execute('SELECT id,fingerprint FROM tokens WHERE lower(label)=lower(?)',(to,)).fetchall()
  if len(rows)==1: target=rows[0]['id']
  elif rows:
   if not rows[0]['fingerprint'] or len({r['fingerprint'] for r in rows})!=1: raise ValueError('Several devices have that name: use the device id')
   target=_pc(rows[0]['fingerprint'])
  else:
   pcs={_pc(r['fingerprint']) for r in c.execute('SELECT fingerprint,info FROM tokens WHERE fingerprint IS NOT NULL') if _info(r['info']).get('hostname','').casefold()==to.casefold()}
   if len(pcs)!=1: raise ValueError('No device with that id or name' if not pcs else 'Several computers have that name: use the computer id')
   target=pcs.pop()
 if target==device_id or (target.startswith('pc-') and target==_own_pc(c,device_id)): raise ValueError('That is this computer')
 return target
def handoff_create(device_id,project_id,to='',note='',agent=''):
 """Device: ask for a project to be continued on another computer. `to` is a computer (its pc-… id or hostname: every client enrolled on it sees the
 request, whichever picks it up first takes it), one client (device id or name), or empty for whichever computer picks it up first.
 The request holds the project, its current revision, a note and an optional preferred agent name. It is data: the receiving computer's own
 `pickup` command decides what to open. A newer request for the same project replaces an unclaimed older one."""
 if not isinstance(note,str) or len(note)>4000: raise ValueError('The note is limited to 4000 characters')
 if not isinstance(agent,str) or (agent and not NAME_RE.fullmatch(agent)): raise ValueError('agent must be a short name such as codex')
 if not isinstance(to,str): raise ValueError('Invalid target device')
 found=secret_gate('handoffs',device_id,dict(note=note),project_id) if note else {}   # possible secrets in the note (hubstore/secret_checks.py)
 planted_ready([('',note)],'handoff')   # 1.234.0: before the write lock is taken (hubstore/planted_marks.py)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id)
  if not p['revision']: raise ValueError('Nothing to hand off: the project has no checkpoint yet')
  target=_handoff_target(c,to,device_id); _inbox_check(c,target,device_id)   # the receiver's inbox rule (Access settings)
  now=time.time(); id=secrets.token_hex(8)
  _handoffs_tidy(c,now)  # first, so a request that already ran out is recorded as expired, not as superseded
  c.execute("UPDATE handoffs SET status='superseded' WHERE project=? AND status='pending'",(project_id,))
  c.execute("INSERT INTO handoffs VALUES(?,?,?,?,?,?,?,?,'pending',NULL,NULL)",(id,project_id,p['revision'],device_id,target,note,agent,now))
  out=_handoff(c,c.execute('SELECT * FROM handoffs WHERE id=?',(id,)).fetchone())
  if agent and target:  # a hint, not a refusal: the receiving computer's own configuration decides what opens
   rows=_pc_clients(c,target) if target.startswith('pc-') else c.execute('SELECT id,label,info,last_seen,enrolled FROM tokens WHERE id=?',(target,)).fetchall()
   known=[a for r in rows for a in _client(r)['agents']]
   if known and agent not in known: out['warning']=f"{out['to_label']} did not report {agent} as installed (it has: {', '.join(sorted(set(known)))})"
  return with_secrets(out,found)
HANDOFF_STATES=('shown','declined','opened','failed','running','done')  # running/done: an unattended (headless) run on the receiving computer
def _handoffs_tidy(c,now):
 """Expire unanswered handoffs and forget finished ones after the prompts retention time (hub 1.55.0, hubstore/holds.py; 30 days unless the
 owner changed it). A legal hold on the project, or on the person whose key sent or got one, keeps it."""
 c.execute("UPDATE handoffs SET status='expired' WHERE status='pending' AND created<?",(now-HANDOFF_DAYS*86400,))
 c.execute(f"DELETE FROM handoffs WHERE status!='pending' AND created<? AND project NOT IN {HELD_PROJECTS} AND from_device NOT IN {HELD_KEYS} AND to_device NOT IN {HELD_KEYS}",(now-rt_days(c,'prompts')*86400,))
 c.execute('DELETE FROM handoff_reports WHERE handoff NOT IN (SELECT id FROM handoffs)')
def handoffs_pending(device_id):
 """Device: handoffs waiting for this client (addressed to it, to its computer, or to any device), newest first. Its own requests are left out.
 `my_state` is the last thing this client reported about each one (empty if nothing), so its receiver knows whether to ask again."""
 with connect() as c:  # read-only: every receiver polls this; expired rows are skipped here and marked by the next handoff_create
  out=[_handoff(c,r) for r in c.execute("SELECT * FROM handoffs WHERE status='pending' AND created>=? AND to_device IN ('',?,?) AND from_device!=? ORDER BY created DESC",(time.time()-HANDOFF_DAYS*86400,device_id,_own_pc(c,device_id) or device_id,device_id)).fetchall()
   if _inbox_allows(c,device_id,r['from_device'])]
  for d in out: d['my_state']=next((x['state'] for x in reversed(d['reports']) if x['device']==device_id),'')
  return out
def handoff_report(device_id,handoff_id,state,detail=''):
 """Device: tell the sender what happened to a handoff on this computer: shown (the question is on screen), declined, opened (with the agent and
 how it was opened) or failed (with the error); running and done for an unattended run. While it waits, any client it was addressed to can
 report; once claimed, only the client that claimed it. A finished handoff takes no more reports: superseded, cancelled or expired before
 anyone took it, or claimed and already reported done."""
 if state not in HANDOFF_STATES: raise ValueError('state must be one of: '+', '.join(HANDOFF_STATES))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT to_device,from_device,claimed_by,status,created,project,agent FROM handoffs WHERE id=?',(handoff_id,)).fetchone()
  if not r or r['from_device']==device_id or not _inbox_allows(c,device_id,r['from_device']) or not (r['claimed_by']==device_id or (r['status']!='claimed' and r['to_device'] in ('',device_id,_own_pc(c,device_id) or device_id))): raise ValueError('No such handoff for this computer')
  status='expired' if r['status']=='pending' and r['created']<time.time()-HANDOFF_DAYS*86400 else r['status']
  if status in ('superseded','cancelled','expired'): raise ValueError(f'That handoff was {status}: it takes no more reports')
  if c.execute("SELECT 1 FROM handoff_reports WHERE handoff=? AND device=? AND state='done'",(handoff_id,device_id)).fetchone(): raise ValueError('That handoff is done: it takes no more reports')
  c.execute('INSERT INTO handoff_reports VALUES(?,?,?,?,?)',(handoff_id,time.time(),device_id,state,_cut(str(detail),500)))
  c.execute('DELETE FROM handoff_reports WHERE handoff=? AND at NOT IN (SELECT at FROM handoff_reports WHERE handoff=? ORDER BY at DESC LIMIT 20)',(handoff_id,handoff_id))
 alert_handoff(handoff_id,device_id,state)   # the owner's phone or chat, when alerts are on (hubstore/notify.py)
 if state in ('failed','declined'):   # 1.83.0: in the audit trail under the computer that failed or declined it, with its reason
  from hubstore.audit_trail import audit_trail_problem
  audit_trail_problem('handoff_'+state,'failed' if state=='failed' else 'refused','handoff' if state=='failed' else 'declined',
   str(detail) or f'The computer reported the handoff {state} without saying why',key=device_id,target=handoff_id,project=r['project'],agent=r['agent'],
   via='computer',detail=dict(handoff=handoff_id,sent_by=_sender(r['from_device'])))
 return {'reported':True}
def _sender(key):
 from hubstore.holders import _key_label
 try:
  with connect() as c: return _key_label(c,key)
 except Exception: return ''
def handoffs_sent(device_id,limit=10):
 """Device: the handoffs this client sent, newest first, each with its status (pending, claimed, superseded, cancelled, expired) and the reports
 from the receiving computer."""
 with connect() as c: return [_handoff(c,r) for r in c.execute('SELECT * FROM handoffs WHERE from_device=? ORDER BY created DESC LIMIT ?',(device_id,max(1,min(int(limit),50)))).fetchall()]
def handoff_claim(device_id,handoff_id):
 """Device: take a pending handoff so no other computer picks it up as well."""
 with connect() as c:   # 1.234.0: the note is looked at before the write lock is taken
  r=c.execute('SELECT note FROM handoffs WHERE id=?',(handoff_id,)).fetchone()
  if r: planted_ready([('',r['note'])],'handoff',c)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  sender=c.execute('SELECT from_device FROM handoffs WHERE id=?',(handoff_id,)).fetchone()
  if sender and not _inbox_allows(c,device_id,sender[0]): raise ValueError('That handoff is no longer waiting for this computer')
  if c.execute("UPDATE handoffs SET status='claimed',claimed_by=?,claimed=? WHERE id=? AND status='pending' AND created>=? AND to_device IN ('',?,?) AND from_device!=?",(device_id,time.time(),handoff_id,time.time()-HANDOFF_DAYS*86400,device_id,_own_pc(c,device_id) or device_id,device_id)).rowcount!=1: raise ValueError('That handoff is no longer waiting for this computer')
  from hubstore.unsaved import uns_handoff
  return uns_handoff(c,_handoff(c,c.execute('SELECT * FROM handoffs WHERE id=?',(handoff_id,)).fetchone()),device_id)   # 1.277.0: unsaved work on another computer, before the note
def handoffs_list(project_id: str='',limit: int=30,auth: str=''):
 """Recent handoffs between computers, newest first, each with its status: pending, claimed, superseded, cancelled or expired (still
 waiting after the handoff days ran out)."""
 lim=max(1,min(int(limit),200))
 with connect() as c:
  mine=None
  if auth and auth!='web':
   from hubstore.access import _readable
   mine=_readable(c,auth)
  if mine is not None:
   if not mine or (project_id and project_id not in mine): return []
   if not project_id:
    if len(mine)<=500:
     ps=sorted(mine); marks=','.join('?'*len(ps))
     return [_handoff(c,r) for r in c.execute(f"SELECT * FROM handoffs WHERE project IN ({marks}) ORDER BY created DESC LIMIT ?",(*ps,lim)).fetchall()]
    out=[]
    for r in c.execute("SELECT * FROM handoffs ORDER BY created DESC"):
     if r['project'] in mine:
      out.append(_handoff(c,r))
      if len(out)>=lim: break
    return out
  return [_handoff(c,r) for r in c.execute("SELECT * FROM handoffs WHERE ?='' OR project=? ORDER BY created DESC LIMIT ?",(project_id,project_id,lim)).fetchall()]
def handoff_cancel(handoff_id: str):
 """Admin: withdraw a pending handoff."""
 with connect() as c:
  if c.execute("UPDATE handoffs SET status='cancelled' WHERE id=? AND status='pending'",(handoff_id,)).rowcount!=1: raise ValueError('No such pending handoff')
 return {'cancelled':True}
