"""Conversations with an agent (hub 1.241.0, client aihub-1.93.0; docs/talk-with-an-agent.md, static/js/talk.js): write to an agent on one of
your computers, read its answer, write again, and the next message carries the same conversation on.

Every message is a quick task (hubstore/prompt_handoffs.py), so the computer's own rules on who may send, what runs unasked and which tools an
agent may use, the task inbox and routing, limits, alerts, the secret checks, the audit trail and the retention times hold as they do for one.
This module adds what ties them together:

- talks: a person's conversations (owner: a person's id, '' for the hub's own account): a title, where it was sent, and once a computer took a
  message which key has the conversation (device), in the folder of which quick task it runs there (root) and with which agent (ran).
- talk_turns: the messages in order. lead: how many characters of the quick task's prompt are not the person's own words (earlier messages
  quoted, what an agent last did); how: new, resume (the same conversation goes on), fresh (a new one that was given the earlier messages)
  go_on (hub 1.251.0: the first one, the answer to a session's question, which goes on in a copy of that session)
  or session (hub 1.337.0: the first one written into a conversation that began at a computer, hubstore/talk_sessions.py).

Going on. The first message runs in the quick task's own folder on the computer. A later one goes to that same key with the first one's id, and
its client (from aihub-1.93.0) runs the same agent in that folder with the agent's own way of going on (Claude Code --resume or --continue,
codex exec resume, opencode run --session). When that cannot be (an older client, the conversation or its folder is gone, another agent), nothing is
sent or run: the answer says why, and the person may start afresh, which quotes the earlier messages, newest first, cut to fit one quick task.
A conversation is never carried on in a project's folder, and one an agent has open on the computer's screen is not touched.

People. Everybody sees only their own conversations, the hub's own account too; a person's messages go out under their own sign-in, so on a hub
for more than one person they reach only their own computers (hubstore/inbox.py). New tables only."""
import re, time
from hubstore.agent_asks import AK_LINE
from hubstore.ask_files import FILES_MAX, files_at, files_attach, files_check, files_view
from hubstore.db import connect
from hubstore.formats import _cut, _info, _pc
from hubstore.holds import RT_GONE
from hubstore.lookups import _key_person, _multi_user, _page_key, _pc_clients, _pc_name
from hubstore.redact import redact
from hubstore.settings import NAME_RE

TALK_CLIENT=(1,93); TALK_TITLE=80; TALK_PAGE=30; TALK_LIST=50; TALK_REPLY=20000; TALK_NOTE=300; TALK_QUOTED=4000; TALK_ROOM=200
TALK_SPARE=3600   # seconds a conversation whose last message went stays, for the one being written in it now
STOP_AGAIN=45   # seconds after which a second Stop gives a message up without waiting for the computer
_HALF=re.compile('['+chr(0xd800)+'-'+chr(0xdfff)+chr(0)+']')   # half of a character outside the basic plane, or a null: no database keeps one
QUOTE_HEAD=('# Earlier in this conversation','','You have not seen these messages: this is a new start of a conversation the person had with an agent before. They are quoted for you to know what '
 'it is about (the newest ones, cut to fit). The new message is at the end.','')
QUOTE_END=('---','','# The new message','')
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS talks(id TEXT PRIMARY KEY,owner TEXT NOT NULL DEFAULT '',title TEXT NOT NULL DEFAULT '',named INTEGER NOT NULL DEFAULT 0,target TEXT NOT NULL DEFAULT '',
  agent TEXT NOT NULL DEFAULT '',model TEXT NOT NULL DEFAULT '',device TEXT NOT NULL DEFAULT '',root TEXT NOT NULL DEFAULT '',ran TEXT NOT NULL DEFAULT '',gone TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,updated REAL NOT NULL,seen REAL NOT NULL DEFAULT 0,archived INTEGER NOT NULL DEFAULT 0);
 CREATE INDEX IF NOT EXISTS talks_owner ON talks(owner,archived,updated);
 CREATE TABLE IF NOT EXISTS talk_turns(handoff TEXT PRIMARY KEY,talk TEXT NOT NULL,n INTEGER NOT NULL,lead INTEGER NOT NULL DEFAULT 0,how TEXT NOT NULL DEFAULT 'new',
  quoted INTEGER NOT NULL DEFAULT 0,gone TEXT NOT NULL DEFAULT '');
 CREATE UNIQUE INDEX IF NOT EXISTS talk_turns_one ON talk_turns(talk,n);
 ''')

def _line(text,limit): return _cut(' '.join(redact(text).split()),limit)
def _mine_talk(c,owner,id):
 r=c.execute('SELECT * FROM talks WHERE id=? AND owner=?',(id,owner)).fetchone() if isinstance(id,str) and id else None
 if not r: raise ValueError('No such conversation of yours')
 return dict(r)
TURNS='SELECT x.n,x.lead,x.how,x.quoted,x.gone AS turn_gone,h.* FROM talk_turns x JOIN prompt_handoffs h ON h.id=x.handoff WHERE x.talk=?'
def _turns(c,talk,limit=None,before=0):
 """The messages still kept, oldest first (the newest `limit` before number `before`)."""
 sql=TURNS+(' AND x.n<?' if before else '')+' ORDER BY x.n DESC'+(' LIMIT ?' if limit else '')
 return [dict(r) for r in reversed(c.execute(sql,(talk,*([before] if before else []),*([limit] if limit else []))).fetchall())]
def _said(t): return '' if t['prompt']==RT_GONE else t['prompt'][t['lead']:]
def _open(t): return bool(t) and t['status'] in ('pending','claimed')
def _place_name(c,device):
 r=c.execute('SELECT label,fingerprint FROM tokens WHERE id=?',(device,)).fetchone() if device else None
 if not r: return ''
 pc=_pc(r['fingerprint']) if r['fingerprint'] else ''
 return _pc_name(_pc_clients(c,pc),pc) if pc else r['label']
def talk_cannot(c,t,agent=''):
 """Why the conversation cannot go on where it was, in a sentence, or ''."""
 from hubstore.prompt_handoffs import _client_version
 if not t['root']: return 'No agent has taken a message of this conversation yet.'
 if t['gone']: return t['gone']
 if t['device'].startswith('oc_'): return 'A connected app answers from its own chat, so the hub cannot carry its conversation on.'
 r=c.execute('SELECT info FROM tokens WHERE id=?',(t['device'],)).fetchone()
 if not r: return 'The computer that had this conversation is no longer connected to the hub.'
 has=_info(r['info']).get('client',''); v=_client_version(has)
 if not v or v<TALK_CLIENT: return f"{_place_name(c,t['device'])} cannot carry a conversation on yet: its AI Hub client is {has or 'an unknown version'}, and it takes aihub-1.93.0 or newer. Update it (Update all computers, or aihub.py update there)."
 if agent and t['ran'] and agent!=t['ran']: return f"This conversation is with {t['ran']}, so {agent} does not know it."
 return ''

# ---- the earlier messages, for a new start ----
def _talk_quote(turns,message,room):
 """(the text that goes before the message, how many earlier messages it holds). turns: oldest first."""
 out=[]; n=0; room-=len('\n'.join(QUOTE_HEAD+QUOTE_END))+4
 for t in reversed(turns):
  said=_said(t); reply=t['reply'] if t['status'] in ('answered','failed') and t['reply'] and t['reply']!=RT_GONE else ''
  if t['status']!='answered': reply=''
  if not said or (not reply and said.strip()==message.strip()): continue
  each=min(TALK_QUOTED,max(TALK_ROOM,(room-120)//(2 if reply else 1)))
  part=['## The person','',_cut(said,each),'']+(['## The agent','',_cut(reply,each),''] if reply else [])
  text='\n'.join(part)
  if len(text)+1>room: break
  out.append(text); room-=len(text)+1; n+=1
 if not n: return '',0
 return '\n'.join(QUOTE_HEAD)+'\n'+'\n'.join(reversed(out))+'\n'+'\n'.join(QUOTE_END)+'\n',n
def _about_lead(c,owner,about):
 """What an agent last did (Agents now, What agents last did), quoted before the first message: (text, client key, agent)."""
 if not isinstance(about,dict): raise ValueError('about is an agent\'s last result: {client, agent, session}')
 r=c.execute('''SELECT r.*,p.name AS project_name,s.folder,s.task FROM agent_results r LEFT JOIN projects p ON p.id=r.project
   LEFT JOIN agent_status s ON s.device=r.device AND s.agent=r.agent AND s.session=r.session WHERE r.device=? AND r.agent=? AND r.session=?''',
   (str(about.get('client') or ''),str(about.get('agent') or ''),str(about.get('session') or ''))).fetchone()
 if not r: raise ValueError('No result from that agent: it may have been forgotten (activity retention)')
 where=f"the AI Hub project {r['project_name'] or r['project']} (id {r['project']})" if r['project'] else (f"the folder {r['folder']}" if r['folder'] else 'this computer')
 text='\n'.join(['# A message from the owner, about earlier work','',f"Earlier, {r['agent']} on this computer worked in {where}"+(f" on: {r['task']}" if r['task'] else '')+
  f" (session {r['session'] or 'unknown'}).",'','What it reported when it finished:','---',_cut(r['text'],3000),'---','',
  ('Use the AI Hub tools for that project (brief_me first) and save any changes there as its notes ask. ' if r['project'] else '')+'Answer with what you changed, if anything, and how you checked it.',
  '','# The message',''])+'\n'
 return text,r['device'],r['agent']

# ---- sending ----
def talk_send(owner,sender,message,id='',to='',agent='',model='',fresh=False,files=None,about=None,again='',go_on=None,session=None):
 """Send a message: in a conversation (id) or as the first of a new one, to a computer (pc-… id or key), "auto" or whichever takes it first, with
 an agent. Returns {id, handoff, how, quoted, warning or note}; or {id, cannot} with nothing sent when the conversation cannot go on: then
 fresh=true starts afresh with the earlier messages quoted (to and agent may name another place). again: an earlier message of this conversation
 (its quick task) whose files go along once more. go_on (hub 1.251.0, the hub's own code alone): this first message goes on from a session on that
 computer whose turn ended with a question (hubstore/agent_asks.py); go_on(c, quick task) runs with the send, and what it raises sends nothing.
 session (hub 1.337.0, hubweb/session_ops.py alone): a conversation that began at a computer: {place, device, agent, mark, title} for the first message written into it,
 or {turns: [{said, answer}], title} to begin a new one with those quoted."""
 from hubstore.prompt_handoffs import PROMPT_MAX, _tidy, prompt_new
 if not isinstance(message,str): raise ValueError('message must be text')
 message=_HALF.sub(chr(0xfffd),message.replace('\r\n','\n')).strip(); files=files_check(files)
 if not message: raise ValueError('Write a message first')
 if len(message)>PROMPT_MAX: raise ValueError(f'A message is at most {PROMPT_MAX} characters')
 if type(fresh) is not bool: raise ValueError('fresh is true or false')
 if not isinstance(to,str) or not isinstance(agent,str) or (agent and not NAME_RE.fullmatch(agent)): raise ValueError('agent must be a short name such as codex')
 now=time.time(); t=None; how='go_on' if go_on else 'session' if session and 'mark' in session else 'new'; lead=''; quoted=0; was=0; old=[]
 with connect() as c:
  if id:
   c.execute('BEGIN IMMEDIATE'); t=_mine_talk(c,owner,id); was=c.execute('SELECT max(n) FROM talk_turns WHERE talk=?',(id,)).fetchone()[0] or 1
   # What is past its retention time goes first, so it is not quoted; the conversation itself stays, though its last message went (talks_tidy).
   c.execute('UPDATE talks SET updated=? WHERE id=?',(now,id)); _tidy(c,now); turns=_turns(c,id)
   if turns: c.execute('UPDATE talks SET updated=? WHERE id=?',(t['updated'],id))
   if turns and _open(turns[-1]): raise ValueError('The agent still has your last message: wait for its answer, or stop it first')
   how='fresh'
   if t['root'] and not fresh:
    why=talk_cannot(c,t,agent)
    if why: return dict(id=id,cannot=why)
    how='resume'; to=t['device']; agent=t['ran'] or t['agent']; model=model or t['model']
   else:
    to=to or t['target']; agent=agent or t['agent']; model=model or t['model']
    lead,quoted=_talk_quote(turns,message,PROMPT_MAX-len(message))
    if not quoted and not any(_said(x) for x in turns): how='new'
  elif about is not None:
   lead,to,agent=_about_lead(c,owner,about)
   if len(lead)+len(message)>PROMPT_MAX: raise ValueError(f'A message about earlier work is at most {PROMPT_MAX-len(lead)} characters')
  elif session and 'turns' in session:
   lead,quoted=_talk_quote([dict(prompt=x['said'],lead=0,reply=x['answer'],status='answered') for x in session['turns']],message,PROMPT_MAX-len(message)); how='fresh' if quoted else 'new'
  if go_on or how=='session': lead=AK_LINE+'\n\n'   # 1.251.0: on an older hub this would be a task of its own
  if sender=='web' and owner and to and _key_person(c,to)==owner: sender=_page_key(c,owner) or sender   # 1.251.0: the portal reaches the hub account's computers alone, a co-owner's page their own
  if again:
   if not id or not isinstance(again,str) or again not in {x['id'] for x in turns}: raise ValueError('That message is no longer here, so its files are not either: add them again')
   old=[x['id'] for x in files_at(c,'h:'+again)]
   if len(old)+len(files)>FILES_MAX: raise ValueError(f'At most {FILES_MAX} files with one request, and {len(old)} go along from the message before')
 tid=id or 'tk_'+_token()
 def link(c,handoff):   # inside the quick task's own transaction, so no computer ever sees it without its conversation
  last=c.execute('SELECT x.n,h.status FROM talk_turns x LEFT JOIN prompt_handoffs h ON h.id=x.handoff WHERE x.talk=? ORDER BY x.n DESC LIMIT 1',(tid,)).fetchone()
  if last and last['status'] in ('pending','claimed'): raise ValueError('The agent still has your last message: wait for its answer, or stop it first')
  if not id: c.execute('INSERT INTO talks(id,owner,title,target,agent,model,created,updated,seen) VALUES(?,?,?,?,?,?,?,?,?)',(tid,owner,_line((session or {}).get('title') or message,TALK_TITLE),to,agent,model,now,now,now))
  else:
   c.execute('UPDATE talks SET updated=?,archived=0 WHERE id=?',(now,tid))
   if how!='resume': c.execute("UPDATE talks SET target=?,agent=?,model=?,root='',device='',ran='',gone='' WHERE id=?",(to,agent,model,tid))
  c.execute('INSERT INTO talk_turns(handoff,talk,n,lead,how,quoted) VALUES(?,?,?,?,?,?)',(handoff,tid,(last['n'] if last else was)+1,len(lead),how,quoted))
  files_attach(c,owner,files,'h:'+handoff,old)
  if how=='session': _sessions().ts_bind(c,tid,session['place'],session['device'],session['agent'],session['mark'])
  elif id and how!='resume': c.execute('DELETE FROM talk_on WHERE talk=?',(tid,))   # it began afresh: elsewhere, or as another conversation
  if go_on: go_on(c,handoff)
 h=prompt_new(sender,lead+message,to,agent,model,files=bool(files or old),link=link)
 return dict(id=tid,handoff=h['id'],how=how,quoted=quoted,**{k:h[k] for k in ('warning','note','warnings','secrets') if h.get(k)})
def _sessions():
 import hubstore.talk_sessions as ts   # not at the top: store.py loads it after this one
 return ts
def _token():
 import secrets
 return secrets.token_hex(8)
def talk_from(owner,sender,handoff_id):
 """Go on from a finished quick task of yours: the conversation it belongs to, or a new one that begins with it. Returns {id}."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); h=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(handoff_id,)).fetchone() if isinstance(handoff_id,str) else None
  have=c.execute('SELECT t.id,t.owner FROM talk_turns x JOIN talks t ON t.id=x.talk WHERE x.handoff=?',(handoff_id,)).fetchone() if h else None
  if have and have['owner']==owner: return {'id':have['id']}
  if not h or have or not (h['from_device']==sender or (owner and _key_person(c,h['from_device'])==owner)): raise ValueError('No such quick task of yours')
  if c.execute('SELECT 1 FROM text_runs WHERE handoff=?',(handoff_id,)).fetchone(): raise ValueError('No such quick task of yours')   # 1.252.0: it has a page of its own
  if h['project'] or c.execute('SELECT 1 FROM board_tasks WHERE handoff=?',(handoff_id,)).fetchone(): raise ValueError('That is work of the board: reply on its task there')
  if h['status'] in ('pending','claimed'): raise ValueError('That task has no answer yet: go on once it has one')
  now=time.time(); id='tk_'+_token(); took=h['claimed_by'] or ''
  if h['to_device']=='route':
   import json
   try: needs=json.loads(h['route'] or '{}').get('needs') or []
   except ValueError: needs=[]
   target='auto'+(':'+','.join(needs) if needs else '')
  else: target=h['to_device']
  title=_line(h['prompt'],TALK_TITLE) if h['prompt']!=RT_GONE else ''
  c.execute('INSERT INTO talks(id,owner,title,target,agent,model,device,root,created,updated,seen) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
   (id,owner,title,target,h['agent'],h['model'],took,handoff_id if took and h['status'] in ('answered','failed') else '',h['created'],now,now))
  c.execute("INSERT INTO talk_turns(handoff,talk,n) VALUES(?,?,1)",(handoff_id,id))
 return {'id':id}

# ---- what the computer is told, and tells (hubstore/prompt_handoffs.py, client aihub-1.93.0) ----
def talk_claimed(c,handoff_id,device_id,claiming=False):
 """For a claim: {id, folder (the quick task whose folder holds the conversation), resume, agent} when the task is a message of a conversation, else
 None. Taking a first message makes this computer the one that has the conversation."""
 x=c.execute('SELECT x.*,t.root,t.ran FROM talk_turns x JOIN talks t ON t.id=x.talk WHERE x.handoff=?',(handoff_id,)).fetchone()
 if not x: return None
 if x['how']!='resume':
  out=dict(id=x['talk'],folder=handoff_id,resume=False,agent='')
  if x['how']=='go_on':   # 1.251.0: the answer to a turn that ended with a question: a copy of that session goes on, or nothing runs
   from hubstore.agent_asks import agent_ask_goes_on
   on,why=agent_ask_goes_on(c,handoff_id,claiming)
   if claiming and why: raise ValueError(why)
   out['go_on']=on or {}   # {}: the client runs nothing then either
  if x['how']=='session':   # 1.337.0: into a conversation that began at this computer, or nothing runs
   on=_sessions().ts_of(c,x['talk']); out['session']=dict(mark=on['mark'],agent=on['agent']) if on else {}
  if claiming: c.execute("UPDATE talks SET root=?,device=?,ran='',gone='' WHERE id=?",(handoff_id,device_id,x['talk']))
  return out
 return dict(id=x['talk'],folder=x['root'],resume=True,agent=x['ran'])
def talk_refused(id,device_id):
 """Hub 1.251.0, before a computer takes an answer to a session's question: one that may no longer go on ends here with the reason, and is not given
 out. An older client would run it as a task of its own, so it does not get it either."""
 from hubstore.agent_asks import AK_CLIENT, agent_ask_goes_on
 from hubstore.prompt_handoffs import _addressed, _client_version
 with connect() as c:
  x=c.execute("SELECT how FROM talk_turns WHERE handoff=? AND how IN ('go_on','session')",(id,)).fetchone()
  if not x: return ''
  c.execute('BEGIN IMMEDIATE'); h=c.execute("SELECT * FROM prompt_handoffs WHERE id=? AND status='pending'",(id,)).fetchone()
  if not h or not _addressed(c,h,device_id): return ''
  now=time.time(); r=c.execute('SELECT info FROM tokens WHERE id=?',(device_id,)).fetchone(); info=_info(r['info'] or '')
  if x['how']=='session': why='' if (_client_version(info.get('client','')) or (0,0))>=_sessions().TS_CLIENT else 'The AI Hub client on that computer is too old to go on with a conversation that began there, so nothing was run. Update it there (aihub.py update).'
  else: why=agent_ask_goes_on(c,id)[1] or ('' if info.get('answers') or (_client_version(info.get('client','')) or (0,0))>=AK_CLIENT else 'The AI Hub client on that computer is too old to go on with a session, so nothing was run. Update it there (aihub.py update).')
  if why: c.execute("UPDATE prompt_handoffs SET status='failed',finished=?,detail='',reply=?,progress='' WHERE id=?",(now,why,id)); talk_stamp(c,id,now)
 if why:
  from hubstore.notify_events import alert_prompt_handoff
  alert_prompt_handoff(device_id,True,id)
 return why
def talk_goes_on(c,ids):
 """Which of these quick tasks go on from a session on a computer: the answer to its question or a message into it (1.337.0), and what the person writes after that."""
 return {r[0] for i in range(0,len(ids),400) for r in c.execute(f"""SELECT x.handoff FROM talk_turns x JOIN talks t ON t.id=x.talk WHERE x.handoff IN ({','.join('?'*len(ids[i:i+400]))})
  AND (x.how IN ('go_on','session') OR (x.how='resume' AND EXISTS (SELECT 1 FROM talk_turns y WHERE y.handoff=t.root AND y.how IN ('go_on','session'))))""",ids[i:i+400])}
def talk_no_agent(id):
 """For what agents and apps call (hubweb/mcp_tools.py): an answer to a session is for that session's copy alone, which the computer's client starts. No other
 agent there reads, takes or answers it."""
 if not isinstance(id,str): return
 with connect() as c:
  if talk_goes_on(c,[id]): raise ValueError('That is the answer to a session on that computer: its AI Hub client goes on with it there by itself. Leave it')
def talk_earlier(c,handoff_id):
 """The quick tasks before this message whose files a conversation that starts afresh takes along (hubstore/ask_files.py)."""
 x=c.execute("SELECT talk,n FROM talk_turns WHERE handoff=? AND how='fresh'",(handoff_id,)).fetchone()
 return [r[0] for r in c.execute('SELECT handoff FROM talk_turns WHERE talk=? AND n<? ORDER BY n',(x['talk'],x['n']))] if x else []
def talk_report(device_id,handoff_id: str,agent: str='',gone: str='',mark: str='',copy: bool=False):
 """Device (client aihub-1.93.0): about a message of a conversation this computer has taken: agent, the one that runs it; gone, why the
 conversation cannot go on there (its folder or the agent's own record of it is no longer on the computer), before the answer goes back as failed; mark and
 copy (client aihub-1.107.0): in which conversation of the computer the message goes on, by its fingerprint, and whether that is a new copy of the one it was written into."""
 if not isinstance(agent,str) or (agent and not NAME_RE.fullmatch(agent)): raise ValueError('agent must be a short name such as codex')
 if not isinstance(gone,str): raise ValueError('gone must be text')
 if not isinstance(mark,str) or (mark and not re.fullmatch('[0-9a-f]{12}',mark)) or type(copy) is not bool: raise ValueError('mark is 12 hex digits and copy true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); h=c.execute('SELECT status,claimed_by FROM prompt_handoffs WHERE id=?',(handoff_id,)).fetchone()
  x=c.execute('SELECT talk FROM talk_turns WHERE handoff=?',(handoff_id,)).fetchone()
  if not x or not h or h['status']!='claimed' or h['claimed_by']!=device_id: raise ValueError('That is not a message this computer has taken')
  if agent: c.execute('UPDATE talks SET ran=? WHERE id=?',(agent,x['talk']))
  if mark: _sessions().ts_went(c,x['talk'],mark,copy)
  if gone:
   why=_line(gone,TALK_NOTE)
   c.execute('UPDATE talks SET gone=? WHERE id=?',(why,x['talk'])); c.execute('UPDATE talk_turns SET gone=? WHERE handoff=?',(why,handoff_id))
 return {'saved':True}
def talk_stamp(c,handoff_id,now):
 """An answer came: its conversation goes to the top of the list."""
 c.execute('UPDATE talks SET updated=? WHERE id=(SELECT talk FROM talk_turns WHERE handoff=?)',(now,handoff_id))
def talk_ids(owner,handoffs):
 """{quick task: its conversation} for this person's own (the lists of quick tasks link to them)."""
 out={}; handoffs=list(handoffs)
 with connect() as c:
  for i in range(0,len(handoffs),400):
   part=handoffs[i:i+400]
   out.update({r[0]:r[1] for r in c.execute(f"SELECT x.handoff,x.talk FROM talk_turns x JOIN talks t ON t.id=x.talk WHERE t.owner=? AND x.handoff IN ({','.join('?'*len(part))})",(owner,*part))})
 return out

# ---- reading ----
def _state(t):
 """Where the last message stands, in a word for lists."""
 if not t: return ''
 return {'pending':'waiting','claimed':'working'}.get(t['status'],t['status'])
def talks_list(owner,q='',archived=False,limit=TALK_LIST):
 """This person's conversations, newest first: {rows, more}. q: only those with these words in their title, a message or an answer.
 archived: the closed ones; None: both."""
 if not isinstance(q,str) or type(archived) is not bool and archived is not None: raise ValueError('q is text and archived is true or false')
 limit=max(1,min(int(limit),200)); words=q.casefold().split()
 with connect() as c:
  rows=[]; more=False
  for t in c.execute('SELECT * FROM talks WHERE owner=?'+('' if archived is None else ' AND archived=?')+' ORDER BY updated DESC,id',(owner,*(() if archived is None else (int(archived),)))).fetchall():
   hit=''
   if words:
    text=t['title'].casefold()
    if not all(w in text for w in words):
     for x in reversed(_turns(c,t['id'])):
      hit=next((s for s in (x['reply'] or '',_said(x)) if s!=RT_GONE and all(w in s.casefold() for w in words)),'')
      if hit: break
     else: continue
   if len(rows)>=limit: more=True; break
   last=(_turns(c,t['id'],1) or [None])[0]
   text=(hit or (last['reply'] if last and last['reply'] else _said(last) if last else '')) or ''
   if hit:
    at=min((i for i in (hit.casefold().find(w) for w in words) if i>=0),default=0); text=hit[max(0,at-40):]
   rows.append(dict(id=t['id'],title=t['title'],created=t['created'],updated=t['updated'],archived=bool(t['archived']),agent=t['ran'] or t['agent'],computer=_place_name(c,t['device']) or _to_name(c,t['target']),
    state=_state(last),text=_cut(' '.join(text[:2000].split()),160) if text!=RT_GONE else '',new=bool(last and last['status'] in ('answered','failed') and (last['finished'] or 0)>t['seen'])))
 return dict(rows=rows,more=more)
def _to_name(c,target):
 from hubstore.prompt_handoffs import _target_label
 return 'The hub picks' if target.casefold().startswith('auto') else 'Any computer' if not target else _target_label(c,target)
def _turn_view(c,x,now,whole=False):
 from hubstore.prompt_handoffs import _hint, _view
 v=_view(c,x_row(x),full=True); said=_said(x); reply=x['reply'] or ''
 out=dict(handoff=x['id'],n=x['n'],said=said,removed=x['prompt']==RT_GONE,at=x['created'],claimed=x['claimed'],how=x['how'],quoted=x['quoted'],status=v['status'],finished=x['finished'],gone=x['turn_gone'],
  reply='' if reply==RT_GONE else reply if whole else reply[:TALK_REPLY],reply_length=len(reply),reply_removed=reply==RT_GONE,files=files_view(c,'h:'+x['id']))
 if v['status'] in ('pending','claimed'):
  live=c.execute('SELECT text,updated FROM board_live WHERE handoff=?',(x['id'],)).fetchone()
  line=next((l for l in reversed((live['text'][-4000:] if live else '').splitlines()) if l.strip()),'')
  out['doing']=_cut(' '.join(line.split()),160) or (x['detail'] if x['progress']=='running' else '')
  out['asking']=x['progress']=='shown' and not x['detail']; out['taken_by']=v['claimed_label'] and (_place_name(c,x['claimed_by']) or v['claimed_label'])
  out['hint']=_hint(c,v,now) or (v['route']['note'] if x['status']=='pending' and v.get('route') and not v['route']['routed_to'] else '')
  out['stopping']=bool(c.execute("SELECT 1 FROM board_steers WHERE handoff=? AND state IN ('waiting','sent')",(x['id'],)).fetchone())
 elif v['status']!='answered': out['why']=x['detail'] or ''
 return out
def x_row(x): return {k:v for k,v in x.items() if k not in ('n','lead','how','quoted','turn_gone')}
def talk_get(owner,id,before=0,stamp='',watch=True,reads=None):
 """One conversation of yours with its newest messages (or those before number `before`), oldest first. stamp: what the last answer gave; when
 nothing changed since, only {same: true} comes back. watch: you are looking at it, so its computer reports more often and the answer counts as seen.
 reads(c, project): whether you may read that project: then each finished message has the saves its run made (hub 1.337.0). session: the conversation of a computer it goes on in."""
 if not isinstance(before,int) or isinstance(before,bool) or before<0: raise ValueError('before is a message\'s number')
 now=time.time()
 with connect() as c:
  t=_mine_talk(c,owner,id); rows=_turns(c,id,TALK_PAGE+1,before); more=len(rows)>TALK_PAGE; rows=rows[-TALK_PAGE:]
  turns=[_turn_view(c,x,now) for x in rows]; last=rows[-1] if rows and not before else None
  if watch and not before:
   if last and last['status']=='claimed': c.execute('UPDATE board_live SET watched=? WHERE handoff=?',(now,last['id']))
   if last and (last['finished'] or 0)>t['seen']: c.execute('UPDATE talks SET seen=? WHERE id=?',(now,id))
  first=c.execute('SELECT min(n) FROM talk_turns x JOIN prompt_handoffs h ON h.id=x.handoff WHERE x.talk=?',(id,)).fetchone()[0]
  why=talk_cannot(c,t) if t['root'] else ''; on=_sessions().ts_of(c,id)
  out=dict(id=id,title=t['title'],archived=bool(t['archived']),agent=t['ran'] or t['agent'],target=t['target'],model=t['model'],computer=_place_name(c,t['device']) or _to_name(c,t['target']),
   turns=turns,more=more,older_gone=first is None or first>1,busy=_open(last),cannot='' if _open(last) else why,session=_sessions().ts_id(on['place'],on['mark']) if on else '',copied=bool(on and on['was']))
 if reads:
  saves=_sessions().ts_task_saves(id,turns,reads)
  for x in turns: x['saves']=saves.get(x['handoff'],[])
 import hashlib, json
 mark=hashlib.sha256(json.dumps(out,sort_keys=True).encode()).hexdigest()[:16]
 return dict(same=True,stamp=mark) if stamp and stamp==mark else dict(out,stamp=mark)
def talk_message(owner,handoff_id):
 """One message of yours with its answer whole (a long one comes cut in talk_get)."""
 with connect() as c:
  x=c.execute('SELECT x.talk FROM talk_turns x JOIN talks t ON t.id=x.talk WHERE x.handoff=? AND t.owner=?',(handoff_id,owner)).fetchone() if isinstance(handoff_id,str) else None
  row=next((dict(r) for r in c.execute(TURNS+' AND x.handoff=?',(x['talk'],handoff_id))),None) if x else None
  if not row: raise ValueError('No such message of yours')
  return _turn_view(c,row,time.time(),whole=True)
def talk_places(owner):
 """Where this person can send a message: their computers with the agents each has, whether it listens now and whether it can carry a
 conversation on and take files (its client is new enough)."""
 from hubstore.agent_catalog import _catalog
 from hubstore.lookups import _client
 from hubstore.prompt_handoffs import LISTEN_MINUTES, RECEIVER_CLIENT, _client_version, _routing
 now=time.time(); out={}
 with connect() as c:
  _routing(); multi=_multi_user(c); catalog=_catalog(c); seen={r[0]:r[1] for r in c.execute('SELECT device,seen FROM routing_seen')}
  for r in c.execute("SELECT id,label,info,last_seen,enrolled,fingerprint,restricted,expires FROM tokens WHERE substr(id,1,3) NOT IN ('oc_','ps_') ORDER BY label").fetchall():
   if (multi or owner) and _key_person(c,r['id'])!=owner: continue
   if r['expires'] and r['expires']<=now: continue
   k=_client(r); v=_client_version(_info(r['info']).get('client',''))
   if not v: continue   # a key no AI Hub client uses
   pc=_pc(r['fingerprint']) if r['fingerprint'] else r['id']
   p=out.setdefault(pc,dict(id=pc,name=_pc_name(_pc_clients(c,pc),pc) if r['fingerprint'] else r['label'],agents={},listens=False,takes=False,goes_on=False,last_seen=0))
   cat=catalog.get(r['id'],{})
   for a in list(dict.fromkeys(k['agents']+list(cat))):
    if cat and a in cat and not cat[a]['unattended']: continue   # it cannot run there without a person
    p['agents'].setdefault(a,(cat.get(a) or {}).get('name') or a)
   p['listens']=p['listens'] or (seen.get(r['id']) or 0)>=now-LISTEN_MINUTES*60; p['takes']=p['takes'] or v>=RECEIVER_CLIENT
   p['goes_on']=p['goes_on'] or v>=TALK_CLIENT; p['last_seen']=max(p['last_seen'],r['last_seen'] or 0)
 return [dict(p,agents=[dict(id=a,name=n) for a,n in sorted(p['agents'].items(),key=lambda x:x[1].casefold())]) for p in sorted(out.values(),key=lambda p:(not p['listens'],p['name'].casefold()))]

# ---- changing ----
def talk_set(owner,id,title=None,archived=None):
 """Rename a conversation, or put it away (archived) and back."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _mine_talk(c,owner,id)
  if title is not None:
   if not isinstance(title,str) or not title.strip(): raise ValueError('Give it a name')
   c.execute('UPDATE talks SET title=?,named=1 WHERE id=?',(_line(_HALF.sub(chr(0xfffd),title),TALK_TITLE),id))
  if archived is not None:
   if type(archived) is not bool: raise ValueError('archived is true or false')
   c.execute('UPDATE talks SET archived=? WHERE id=?',(int(archived),id))
  t=_mine_talk(c,owner,id)
 return dict(id=id,title=t['title'],archived=bool(t['archived']))
def talk_stop(owner,id):
 """Stop the message an agent has now. One nobody took yet is withdrawn at once; one that runs is stopped on its computer within seconds, when
 its client sends a live view; from any other client only the answer is given up ({stopped, note}) and the agent may go on until it is done."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _mine_talk(c,owner,id); x=(_turns(c,id,1) or [None])[0]
  if not _open(x): raise ValueError('The agent is not working on a message of this conversation now')
  live=c.execute('SELECT client,updated FROM board_live WHERE handoff=?',(x['id'],)).fetchone()
  steer=c.execute("SELECT created FROM board_steers WHERE handoff=? AND kind='takeover' AND state IN ('waiting','sent') ORDER BY created LIMIT 1",(x['id'],)).fetchone()
  if x['status']=='claimed' and live and live['client'] and live['updated']>now-90 and not (steer and steer['created']<now-STOP_AGAIN):
   if not steer:
    c.execute("INSERT INTO board_steers(id,task,handoff,kind,text,by_who,state,created) VALUES(?,'',?,'takeover','','you','waiting',?)",('st_'+_token(),x['id'],now))
   return dict(stopping=True)
  c.execute("UPDATE prompt_handoffs SET status='cancelled',finished=?,detail='Stopped' WHERE id=? AND status IN ('pending','claimed')",(now,x['id']))
  c.execute("UPDATE board_steers SET state='failed',done=? WHERE handoff=? AND state IN ('waiting','sent')",(now,x['id']))
 return dict(stopped=True,note='' if x['status']=='pending' else 'The answer will not come back. The agent may still be running on its computer until it is done.')

# ---- how long they stay ----
def talks_tidy(c,now=None):
 """Messages go with their quick tasks (retention, holds); a conversation goes with its last message (one being written in now stays a while: talk_send), and a title made from a message that is gone goes too."""
 c.execute('DELETE FROM talk_turns WHERE NOT EXISTS (SELECT 1 FROM prompt_handoffs h WHERE h.id=talk_turns.handoff)')
 c.execute('DELETE FROM talks WHERE updated<? AND NOT EXISTS (SELECT 1 FROM talk_turns x WHERE x.talk=talks.id)',((now or time.time())-TALK_SPARE,))
 c.execute('DELETE FROM talk_on WHERE NOT EXISTS (SELECT 1 FROM talks WHERE talks.id=talk_on.talk)')
 c.execute("UPDATE talks SET title='' WHERE named=0 AND title<>'' AND NOT EXISTS (SELECT 1 FROM talk_turns x JOIN prompt_handoffs h ON h.id=x.handoff WHERE x.talk=talks.id AND x.n=1 AND h.prompt<>?)",(RT_GONE,))
