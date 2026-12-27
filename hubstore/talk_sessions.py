"""Conversations that began at a computer, in Talk: the part that reads and writes the database (hub 1.337.0, client aihub-1.107.0; hubweb/talk_line.py has what the
computers say, in memory; hubweb/session_ops.py, docs/talk-with-an-agent.md "Conversations that began at a computer").

One conversation is known by its place (the computer, pc-…, or the key of a connected app) and its mark (hubstore/talk_find.py: a fingerprint of the agent's own id for
it, which a computer keeps to itself), and its address in Talk is cs_<place>_<mark>. Nothing said in one is written here. The tables:

- talk_on: which conversation a conversation of Talk goes on in (mark), and the one it was copied from (was) when that one was open on the screen.
- talk_closed: the ones a person closed, with how much they had written in it by then: writing more in it opens it again.
- save_sessions: which conversation a save was from, as the computer that saved it said right after (talk_save).

Files. What a turn saved is told from the hub's own record (file_versions), never from what the agent wrote: a save counts as the conversation's when the computer said so
at the save, when it was saved under that agent session's id, when the agent's own tools printed its revision and it is there, made in that turn by a key of this person,
or when its summary is the turn's answer, which is how a client's save at the end of a turn is named. Another save that computer made meanwhile in the project is
told apart: nobody can say which conversation it was from."""
import json, re, time
from hubstore.db import connect
from hubstore.formats import _cut, _info, _pc
from hubstore.lookups import _key_person, _multi_user, _pc_clients, _pc_name
from hubstore.settings import NAME_RE

TS_CLIENT=(1,107); TS_AWAKE=150; TS_AFTER=900; TS_FILES=50; TS_SAVES=20; TS_KEEP=400   # seconds since its last request in which a computer counts as on, and after a turn's end in which its save may come; files of one save, saves of a report; days
TS_ID=re.compile(r'cs_([\w.:-]{1,80})_([0-9a-f]{12})'); TS_MARK=re.compile(r'[0-9a-f]{12}')
TS_NAMES={'claude':'Claude Code','codex':'Codex','opencode':'OpenCode'}
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS talk_on(talk TEXT PRIMARY KEY,place TEXT NOT NULL,device TEXT NOT NULL,agent TEXT NOT NULL,mark TEXT NOT NULL,was TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS talk_closed(owner TEXT NOT NULL DEFAULT '',place TEXT NOT NULL,mark TEXT NOT NULL,messages INTEGER NOT NULL DEFAULT 0,task TEXT NOT NULL DEFAULT '',at REAL NOT NULL,PRIMARY KEY(owner,place,mark));
 CREATE TABLE IF NOT EXISTS save_sessions(project TEXT NOT NULL,revision INTEGER NOT NULL,device TEXT NOT NULL,mark TEXT NOT NULL,PRIMARY KEY(project,revision));
 ''')

def ts_mark(agent,session):
 import hashlib
 return hashlib.sha256(f'aihub-find:{agent}:{session}'.encode()).hexdigest()[:12]   # as the client has it (client/aihubclient/talk_find.py mark_of)
def ts_id(place,mark): return f'cs_{place}_{mark}'
def ts_parse(id):
 m=TS_ID.fullmatch(id) if isinstance(id,str) else None
 if not m: raise ValueError('No such conversation of yours')
 return m.groups()
def ts_name(agent): return TS_NAMES.get(agent,agent or 'The agent')

# ---- the places of a person ----
def ts_places(owner,listening):
 """{place: {place, name, keys, line: the key whose computer lets its conversations be read now or '', state: ready, not_on, off, old or app, client}} of this person
 (owner '': the hub's own account). listening(key): whether its waiting call is open with `talks on`."""
 from hubstore.prompt_handoffs import _client_version
 now=time.time(); out={}; rank=('ready','not_on','off','old','app')
 with connect() as c:
  multi=_multi_user(c)
  for t in c.execute('SELECT id,label,info,fingerprint,last_seen,expires FROM tokens').fetchall():
   if t['id'].startswith('ps_') or (multi or owner) and _key_person(c,t['id'])!=owner: continue
   place=_pc(t['fingerprint']) if t['fingerprint'] else t['id']; has=_info(t['info']).get('client',''); v=_client_version(has); gone=bool(t['expires'] and t['expires']<=now)
   state='app' if not t['fingerprint'] else 'old' if not v or v<TS_CLIENT else 'ready' if not gone and listening(t['id']) else 'off' if gone or now-(t['last_seen'] or 0)>TS_AWAKE else 'not_on'
   p=out.setdefault(place,dict(place=place,name=_pc_name(_pc_clients(c,place),place) if t['fingerprint'] else t['label'],keys=[],line='',state='app',client=''))
   p['keys'].append(t['id'])
   if rank.index(state)<rank.index(p['state']): p.update(state=state,client=has)
   if state=='ready' and not p['line']: p['line']=t['id']
 return out
def ts_cannot(place,agent,gone=False):
 """Why a reply cannot go on in a conversation there, in a sentence, or ''."""
 n=place['name']
 if place['state']=='app': return f"It belongs to {n}, an app of its own that takes no messages from the hub. Go on with it there."
 if agent!='claude': return f"{ts_name(agent)} has no known safe way to go on with a conversation from here. Go on with it on {n}."
 if place['state']=='old': return f"{n} has {'AI Hub client '+place['client'] if place['client'] else 'an AI Hub client of an unknown version'}, and this takes aihub-1.107.0 or newer. Update it (Update all computers, or aihub.py update there), then type there: aihub.py talks on"
 if place['state']=='not_on': return f"{n} does not let its conversations be read and answered from the hub. To allow it, type there: aihub.py talks on"
 if place['state']=='off': return f"{n} is not on now, or its AI Hub client is not running (aihub.py agent)."
 return 'That conversation is no longer on '+n+'.' if gone else ''
def ts_reported(keys):
 """What the agents at these keys reported (Agents now), without what the hub itself runs there."""
 marks=','.join('?'*len(keys)); now=time.time()
 if not keys: return []
 with connect() as c:
  rows=c.execute(f'''SELECT a.*,r.text AS result,r.at AS result_at FROM agent_status a LEFT JOIN agent_results r ON r.device=a.device AND r.agent=a.agent AND r.session=a.session
   WHERE a.device IN ({marks}) ORDER BY a.updated DESC''',tuple(keys)).fetchall()
 return [dict(dict(r),mark=ts_mark(r['agent'],r['session']),busy=r['state'] if r['state']!='stopped' and r['updated']>now-1800 else '') for r in rows if not r['session'].startswith('run:')]
def ts_project_names(ids):
 ids=[x for x in set(ids) if x]
 if not ids: return {}
 with connect() as c: return {r[0]:r[1] for r in c.execute(f"SELECT id,name FROM projects WHERE id IN ({','.join('?'*len(ids))})",ids)}

def _ts_listed(c,rows):
 """Agents now: the address in Talk of the conversation each row is of (static/js/agents-now.js)."""
 for r in rows:
  if r.get('session') and not r.get('run') and not r['session'].startswith('run:'): r['conversation']=ts_id(r['computer'] or r['client'],ts_mark(r['agent'],r['session']))
from hubstore.agent_status import LISTED   # noqa: E402
LISTED.append(_ts_listed)

# ---- closed, and open again ----
def ts_close(owner,place,mark,closed,messages=0,task=''):
 """Take a conversation out of the ongoing ones, or bring it back. It goes on being found, and nothing that runs in it is stopped."""
 with connect() as c:
  if closed: c.execute('INSERT OR REPLACE INTO talk_closed VALUES(?,?,?,?,?,?)',(owner,place,mark,int(messages or 0),ts_mark('',task) if task else '',time.time())); c.execute('DELETE FROM talk_closed WHERE at<?',(time.time()-TS_KEEP*86400,))
  else: c.execute('DELETE FROM talk_closed WHERE owner=? AND place=? AND mark=?',(owner,place,mark))
def ts_closed(owner,rows):
 """The (place, mark) of these rows ({place, mark, messages, task}) that are closed. One in which the person wrote again since is open again."""
 out=set(); again=[]
 with connect() as c:
  had={(r['place'],r['mark']):r for r in c.execute('SELECT * FROM talk_closed WHERE owner=?',(owner,))}
  for x in rows:
   k=(x['place'],x['mark']); r=had.get(k)
   if not r: continue
   if x['messages']>r['messages']>0 or not x['messages'] and x['task'] and r['task'] and ts_mark('',x['task'])!=r['task']: again.append(k)
   else: out.add(k)
  for k in again:
   c.execute('DELETE FROM talk_closed WHERE owner=? AND place=? AND mark=?',(owner,*k))
   c.execute('UPDATE talks SET archived=0 WHERE owner=? AND archived=1 AND id IN (SELECT talk FROM talk_on WHERE place=? AND mark=?)',(owner,*k))
 return out

# ---- the conversation of Talk that goes on in one ----
def ts_bound(owner):
 """{(place, mark): the conversation of Talk that goes on in it}, newest first where there are several."""
 with connect() as c: return {(r['place'],r['mark']):r['talk'] for r in c.execute('SELECT o.* FROM talk_on o JOIN talks t ON t.id=o.talk WHERE t.owner=? ORDER BY t.updated',(owner,))}
def ts_of(c,talk): return c.execute('SELECT * FROM talk_on WHERE talk=?',(talk,)).fetchone()
def ts_bind(c,talk,place,device,agent,mark): c.execute("INSERT OR REPLACE INTO talk_on VALUES(?,?,?,?,?,'')",(talk,place,device,agent,mark))
def ts_went(c,talk,mark,copy):
 """The computer says in which conversation the message goes on: the same, or a copy of it."""
 r=ts_of(c,talk)
 if r and mark!=r['mark']: c.execute('UPDATE talk_on SET mark=?,was=? WHERE talk=?',(mark,r['mark'] if copy else r['was'],talk))

# ---- which files ----
def talk_save(device_id,project_id: str,revision: int,mark: str):
 """Device (client aihub-1.107.0), right after a save of its own: which conversation with an agent it was from (mark: that conversation's fingerprint, never its id),
 so that Talk shows the save's files in it."""
 if not isinstance(project_id,str) or not NAME_RE.fullmatch(project_id): raise ValueError('Invalid project id')
 if type(revision) is not int or not isinstance(mark,str) or not TS_MARK.fullmatch(mark): raise ValueError('revision is a number and mark 12 hex digits')
 with connect() as c:
  r=c.execute('SELECT key,created FROM file_versions WHERE project=? AND revision=? LIMIT 1',(project_id,revision)).fetchone()
  if not r or r['key']!=device_id or r['created']<time.time()-3600: raise ValueError('That is not a save this computer just made')
  c.execute('INSERT INTO save_sessions VALUES(?,?,?,?) ON CONFLICT(project,revision) DO NOTHING',(project_id,revision,device_id,mark))
 return {'saved':True}
def _files(c,project,revision):
 rows=c.execute('SELECT path,op,hash,size FROM file_versions WHERE project=? AND revision=? ORDER BY path',(project,revision)).fetchall(); out=[]
 for r in rows[:TS_FILES]:
  f=dict(path=r['path'],op=r['op'],hash=r['hash'],size=r['size'],revision=revision)
  if r['op']=='delete':   # what can still be looked at is the last one before
   b=c.execute("SELECT hash,size,revision FROM file_versions WHERE project=? AND path=? AND revision<? AND op<>'delete' ORDER BY revision DESC LIMIT 1",(project,r['path'],revision)).fetchone()
   f.update(dict(hash=b['hash'],size=b['size'],revision=b['revision']) if b else dict(hash=''))
  out.append(f)
 return out,max(0,len(rows)-TS_FILES)
def _save(c,names,project,revision,created):
 if project not in names:
  r=c.execute('SELECT name FROM projects WHERE id=?',(project,)).fetchone(); names[project]=r[0] if r else ''
 files,more=_files(c,project,revision)
 return dict(project=project,name=names[project],revision=revision,at=created,files=files,more=more)
def _same(a,b):
 a,b=(' '.join(x.split()).rstrip(' …') for x in (a or '',b or '')); n=min(len(a),len(b))
 return n>=20 and a[:n]==b[:n] and (n==max(len(a),len(b)) or n>=150)   # a long one is kept cut
def ts_saves(owner,place,agent,mark,project,turns,reads):
 """For each turn ({at, end, answer, saves: [[project or '', revision]]}, oldest first): {saves, unsure}. reads(c, project) says whether this person may read it."""
 out=[dict(saves=[],unsure=[]) for _ in turns]
 if not turns: return out
 keys=set(place['keys']); names={}
 with connect() as c:
  multi=_multi_user(c); mine=lambda k: k in keys or k not in ('','web') and _key_person(c,k)==owner and (multi or not owner)
  starts=[t['at']-5 for t in turns]; ends=[min(t['end']+TS_AFTER,starts[i+1] if i+1<len(turns) else 1e12) for i,t in enumerate(turns)]
  said={(r['project'],r['revision']):r for r in c.execute(f"SELECT s.*,p.created FROM save_sessions s JOIN checkpoints p ON p.project=s.project AND p.revision=s.revision WHERE s.mark=? AND s.device IN ({','.join('?'*len(keys))})",(mark,*keys))}
  want={project,*(p for t in turns for p,_ in t['saves']),*(p for p,_ in said)}-{''}; found={}
  for p in want:
   for r in c.execute('SELECT DISTINCT revision,key,session,created FROM file_versions WHERE project=? AND created>=? AND created<=?',(p,starts[0],ends[-1])): found[p,r['revision']]=dict(r)
  for t,a,z in zip(turns,starts,ends):   # a program printed a revision and no project, in a folder that is none
   for p,n in t['saves']:
    if p or project: continue
    rows=c.execute('SELECT DISTINCT project,revision,key,session,created FROM file_versions WHERE revision=? AND created>=? AND created<=?',(n,a,t['end']+TS_AFTER)).fetchall(); rows=[r for r in rows if mine(r['key'])]
    if len(rows)==1: found[rows[0]['project'],n]=dict(rows[0]); t['saves'].append([rows[0]['project'],n])
  other={(r[0],r[1]) for p in want for r in c.execute('SELECT project,revision FROM save_sessions WHERE project=? AND mark<>?',(p,mark))}
  may={p:bool(reads(c,p)) for p,_ in found}
  for (p,n),r in sorted(found.items(),key=lambda x:x[1]['created']):
   if not may[p] or not mine(r['key']): continue
   i=next((i for i in range(len(turns)) if starts[i]<=r['created']<=ends[i]),None); sure=(p,n) in said or bool(r['session']) and ts_mark(agent,r['session'])==mark
   named=next((i for i,t in enumerate(turns) if any((q or project)==p and k==n for q,k in t['saves']) and starts[i]<=r['created']<=t['end']+TS_AFTER),None)
   if (p,n) in other: continue
   if named is not None: i=named; sure=True
   elif not sure and i is not None and r['key'] in keys:
    m=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(p,n)).fetchone()
    try: sure=_same(json.loads(m[0]).get('summary') if m else '',turns[i]['answer'])
    except (ValueError,AttributeError,TypeError): pass
   if i is None or not sure and (r['key'] not in keys or r['session']): continue   # of another person's agent, or of a session that says which
   out[i]['saves' if sure else 'unsure'].append(_save(c,names,p,n,r['created']))
 return out
def ts_report_saves(owner,place,mark,session,reads):
 """The saves of a conversation the hub cannot read: those saved under its id, or said to be from it."""
 with connect() as c:
  marks=','.join('?'*len(place['keys'])); names={}; rows={}
  for r in c.execute(f'''SELECT s.project,s.revision,p.created FROM save_sessions s JOIN checkpoints p ON p.project=s.project AND p.revision=s.revision WHERE s.mark=? AND s.device IN ({marks})''',(mark,*place['keys'])): rows[r[0],r[1]]=r[2]
  if session:
   for r in c.execute('SELECT DISTINCT project,revision,key,created FROM file_versions WHERE session=? ORDER BY created DESC LIMIT 200',(session,)):
    if r['key'] in place['keys'] or r['key'] not in ('','web') and _key_person(c,r['key'])==owner: rows[r['project'],r['revision']]=r['created']
  got=[x for x in sorted(rows.items(),key=lambda x:-x[1]) if reads(c,x[0][0])]
  return [_save(c,names,p,n,at) for (p,n),at in reversed(got[:TS_SAVES])]
_TASKS={}
def ts_task_saves(talk,turns,reads):
 """{quick task: its saves} for finished messages of a conversation of Talk: saved by their own runs (the event id a client gives), or said to be from the conversation."""
 out={}; now=time.time()
 with connect() as c:
  on=ts_of(c,talk); names={}
  for t in turns:
   if t['status'] not in ('answered','failed') or not t['claimed']: continue
   had=_TASKS.get(t['handoff'])
   if had is None:
    hi=(t['finished'] or now)+TS_AFTER; id=t['handoff']; rows=[]
    for r in c.execute('SELECT project,revision,created,metadata FROM checkpoints WHERE created>=? AND created<=?',(t['claimed']-5,hi)):
     try: ev=str(json.loads(r['metadata']).get('event_id') or '')
     except (ValueError,AttributeError): ev=''
     if re.match(rf'(?:task|worker)-{re.escape(id)}(?![\w-])',ev) or on and c.execute('SELECT 1 FROM save_sessions WHERE project=? AND revision=? AND mark IN (?,?)',(r['project'],r['revision'],on['mark'],on['was'] or on['mark'])).fetchone(): rows.append((r['project'],r['revision'],r['created']))
    had=rows
    if now>hi:
     if len(_TASKS)>2000: _TASKS.clear()
     _TASKS[id]=rows
   got=[_save(c,names,*x) for x in had if reads(c,x[0])]
   if got: out[t['handoff']]=got
 return out
