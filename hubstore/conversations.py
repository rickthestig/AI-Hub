"""Which conversation each computer's agents carry on next (hub 1.70.0, client aihub-1.31.0; notes: docs/pending/conversation-per-computer-1.70.0.md).

A handoff picked up on a computer carries on that computer's own latest conversation with the agent on the project (the client's
.aihub/conversations.json, which never leaves the computer). The client reports which conversation that is (conversations_report): per
project and agent, a short fingerprint of the conversation (never its id), the folder inside the project it ran in, when it was last active,
until when a pickup still carries it on, and a short title (the agent's own name for it, else the first line of its first prompt). Never a
transcript, a prompt or an absolute path; titles and folders pass the hub's secret stripping (hubstore/redact.py) before they are kept.

The portal's Computers page lists them (conversations_list) and its Start fresh (conversation_fresh) queues a 'fresh' task for the keys of
that computer that reported the conversation: the client forgets it, so the next pickup there starts a new conversation. On a hub for more
than one person, each person sees and starts fresh only their own computers' (me_conversations, me_conversation_fresh on their own page,
hubweb/sso_ops.py); hub admins with the security role may start fresh, auditors read (hubstore/admins.py). New table only (conversations);
a key's rows go with the key, and rows of a project that is gone, or that the key can no longer read, are not shown.
"""
import re, time
from hubstore.db import connect
from hubstore.formats import _pc
from hubstore.lookups import _pc_name, _restricted
from hubstore.redact import redact
from hubstore.tasks import _queue

CONV_MAX=200; CONV_TITLE_MAX=80; CONV_FOLDER_MAX=200
CONV_AGENT_RE=re.compile(r'[A-Za-z0-9._-]{1,64}')
CONV_REF_RE=re.compile(r'[0-9a-f]{12}')
CONV_PRINTABLE=re.compile(r'[\x00-\x1f\x7f]')
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS conversations(device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,project TEXT NOT NULL,agent TEXT NOT NULL,
  ref TEXT NOT NULL DEFAULT '',folder TEXT NOT NULL DEFAULT '',at REAL NOT NULL,resumes_until REAL NOT NULL DEFAULT 0,title TEXT NOT NULL DEFAULT '',
  reported REAL NOT NULL,PRIMARY KEY(device,project,agent));
 ''')

def _conv_text(value,limit):
 """One line of printable text: control characters go, runs of spaces become one, secrets are stripped, at most `limit` characters."""
 text=' '.join(CONV_PRINTABLE.sub(' ',value).split())
 text=redact(text)
 return text if len(text)<=limit else text[:limit-3].rstrip()+'...'
def _conv_folder(value):
 """A folder inside the project as the client sends it (a/b, '' for the top); anything absolute, odd or climbing out is kept as ''."""
 if not isinstance(value,str) or not value or len(value)>CONV_FOLDER_MAX*2: return ''
 parts=value.replace('\\','/').split('/')
 if value.startswith(('/','\\')) or ':' in value or any(p in ('','.','..') for p in parts) or CONV_PRINTABLE.search(value): return ''
 return _conv_text('/'.join(parts),CONV_FOLDER_MAX)
def _conv_number(value,name):
 if isinstance(value,bool) or not isinstance(value,(int,float)) or value!=value or value<0 or value>1e11: raise ValueError(f'conversations: {name} is a time in seconds')
 return float(value)
def _conv_clean(conversations):
 """[(project, agent, ref, folder, at, until, title)] from a report, checked; ValueError when its shape is off."""
 if not isinstance(conversations,list) or len(conversations)>CONV_MAX:
  raise ValueError(f'conversations: a list of up to {CONV_MAX} {{"project", "agent", "ref", "folder", "at", "until", "title"}}')
 out={}
 for x in conversations:
  if not isinstance(x,dict): raise ValueError('conversations: each is {"project", "agent", "ref", "folder", "at", "until", "title"}')
  pid=x.get('project'); agent=x.get('agent'); ref=x.get('ref') or ''; title=x.get('title') or ''
  if not isinstance(pid,str) or not pid or len(pid)>200: raise ValueError('conversations: project is a project id')
  if not isinstance(agent,str) or not CONV_AGENT_RE.fullmatch(agent): raise ValueError('conversations: agent is a short name such as claude or codex')
  if not isinstance(ref,str) or (ref and not CONV_REF_RE.fullmatch(ref)): raise ValueError('conversations: ref is 12 hex digits or empty')
  if not isinstance(title,str) or len(title)>400: raise ValueError('conversations: title is a short line')
  at=_conv_number(x.get('at'),'at'); until=_conv_number(x.get('until') or 0,'until')
  out[(pid,agent)]=(pid,agent,ref,_conv_folder(x.get('folder')),at,until,_conv_text(title,CONV_TITLE_MAX))
 return list(out.values())
def conversations_report(device_id,conversations: list):
 """Device: report which conversation each agent on this computer carries on next, per project: [{"project", "agent", "ref" (12 hex digits
 of the conversation id's SHA-256, or ''), "folder" (inside the project, '' for its top), "at" (last active), "until" (a pickup carries it on
 until then; 0: this computer always starts a new one), "title" (a short line)}]. The whole list replaces the last one; projects this key
 cannot read are left out. Never send a transcript, a prompt or an absolute path. The AI Hub client (aihub-1.31.0 or newer) reports it by itself."""
 if not device_id or device_id=='web' or device_id.startswith(('ps_','oc_')): raise ValueError('conversations_report is for a computer key; the portal reads what computers report')
 rows=_conv_clean(conversations); now=time.time()
 from hubstore.access import _readable   # here, not at the top: access loads before this module but imports what follows it
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM tokens WHERE id=?',(device_id,)).fetchone(): raise ValueError('Device not found')
  mine=_readable(c,device_id)
  known={r[0] for r in c.execute('SELECT id FROM projects')}
  kept=[r for r in rows if r[0] in known and (mine is None or r[0] in mine)]
  c.execute('DELETE FROM conversations WHERE device=?',(device_id,))
  for pid,agent,ref,folder,at,until,title in kept:
   c.execute('INSERT INTO conversations(device,project,agent,ref,folder,at,resumes_until,title,reported) VALUES(?,?,?,?,?,?,?,?,?)',(device_id,pid,agent,ref,folder,at,until,title,now))
 return {'saved':len(kept),'left_out':len(rows)-len(kept)}
def _conv_rows(c,keys=None):
 """The kept conversations with their computer, key, project name, whether a pickup carries them on and a Start fresh still waiting.
 keys: only these keys' (a person's own); None: every key's."""
 from hubstore.access import _readable
 now=time.time(); out=[]; readable={}
 sql=('SELECT v.*,t.label,t.fingerprint,t.info,t.last_seen,p.name AS project_name FROM conversations v JOIN tokens t ON t.id=v.device '
      'JOIN projects p ON p.id=v.project ORDER BY v.device,p.name,v.agent')
 for r in c.execute(sql).fetchall():
  if keys is not None and r['device'] not in keys: continue
  if r['device'] not in readable: readable[r['device']]=_readable(c,r['device'])
  mine=readable[r['device']]
  if mine is not None and r['project'] not in mine: continue   # its grants or the person's projects changed since the report
  until=r['resumes_until'] or 0
  why='' if until and until>now else 'off' if not until else 'old'
  fresh=c.execute("SELECT status FROM tasks WHERE target=? AND project=? AND kind='fresh' AND name IN (?,'') AND status IN ('pending','running','held') ORDER BY created DESC LIMIT 1",
                  (r['device'],r['project'],r['agent'])).fetchone()
  out.append(dict(computer=_pc(r['fingerprint']) if r['fingerprint'] else '',device=r['device'],label=r['label'],project=r['project'],project_name=r['project_name'],
                  agent=r['agent'],ref=r['ref'],folder=r['folder'],at=r['at'],until=until,title=r['title'],reported=r['reported'],
                  resumes=not why,why=why,fresh=fresh['status'] if fresh else ''))
 return out
def conversations_list(computer: str=''):
 """Admin (portal): which conversation each agent carries on next on each computer, per project: computer (its pc-... id; '' for a key bound
 to no computer), device (the key that reported it) and its label, project and project_name, agent, ref (a short fingerprint that tells two
 conversations apart), folder (inside the project), at (last active), until, resumes (whether the next pickup there carries it on; why is
 'off' when that computer always starts a new one, 'old' when it is older than its handoff_resume_days), title, and fresh (a Start fresh
 still waiting: pending or running). computer: only that computer's (a pc-... id or a key id)."""
 if not isinstance(computer,str): raise ValueError('computer is a computer id (pc-...) or a key id')
 with connect() as c: rows=_conv_rows(c)
 return [r for r in rows if not computer or computer in (r['computer'],r['device'])]
def _conv_fresh(c,computer,project_id,agent,keys,created_by):
 if not isinstance(computer,str) or not computer: raise ValueError('Name the computer (its pc-... id from the Computers page)')
 if not isinstance(project_id,str) or not project_id: raise ValueError('Name the project')
 if not isinstance(agent,str) or (agent and not CONV_AGENT_RE.fullmatch(agent)): raise ValueError('agent is a short name such as claude, or empty for every agent')
 rows=[r for r in _conv_rows(c,keys) if computer in (r['computer'],r['device']) and r['project']==project_id and (not agent or r['agent']==agent)]
 if not rows: raise ValueError('That computer reported no conversation on this project'+(' for '+agent if agent else ''))
 devices=sorted({r['device'] for r in rows}); queued=[]
 for d in devices:
  if _restricted(c,d) and not c.execute('SELECT 1 FROM grants WHERE device=? AND project=?',(d,project_id)).fetchone(): continue   # it could not take the task
  _queue(c,project_id,d,'fresh',agent,None,str(created_by)[:64]); queued.append(d)
 if not queued: raise ValueError('No key on that computer may take this project\'s tasks any more')
 name=_pc_name(c.execute('SELECT info,last_seen FROM tokens WHERE id IN ({})'.format(','.join('?'*len(devices))),devices).fetchall(),computer)
 return {'queued':len(queued),'computer':computer,'name':name,'agents':sorted({r['agent'] for r in rows})}
def conversation_fresh(computer: str,project_id: str,agent: str=''):
 """Admin (portal): Start fresh. The next handoff picked up on this computer (pc-... id, or a key id) for this project starts a new
 conversation instead of carrying on the one listed (agent: that agent's only; empty: every agent's). It is a task for the keys of that
 computer that reported the conversation: the client forgets the conversation when it next checks in (within a minute while its receiver
 runs) and reports again. Nothing on the computer is deleted: the conversation itself stays in the agent, only its place as the next one goes."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  return _conv_fresh(c,computer,project_id,agent,None,'web')
def me_conversations_of(key):
 """A person's own page: the conversations_list rows of their own computers (their own keys only), on a hub for more than one person."""
 from hubstore.sso import _me
 from hubstore.users import _keys_of_person
 with connect() as c:
  person=_me(c,key)
  return _conv_rows(c,set(_keys_of_person(c,person['id'])))
def me_conversation_fresh_of(key,computer,project_id,agent=''):
 """A person's own page: Start fresh on one of their own computers (only their own keys there get the task)."""
 from hubstore.sso import _me
 from hubstore.users import _keys_of_person
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  person=_me(c,key)
  return _conv_fresh(c,computer,project_id,agent,set(_keys_of_person(c,person['id'])),key)
