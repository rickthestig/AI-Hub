"""Text runs (hub 1.252.0, client aihub-1.96.0; docs/ask-the-hub.md): a model is given a text and gives a text back. The shared part of Ask the hub (kind
answer, hubstore/hub_answers.py), suggestions from finished sessions (session) and picking rules out of old chats (pick).

It has no tools, no files, no hub key and no project folder (client/aihubclient/text_runs.py), so words planted in what it reads can spoil an answer but
do nothing. It is a quick task like any other (hubstore/prompt_handoffs.py), so who may send to a computer, the stop switch, a computer's own no, the
secret checks, retention, holds and the audit trail hold as they do for one; what this module adds:

- text_run_writers(owner, projects, sender=...): who can write now. Models on a person's own computers first (what their AI Hub client found there, only
  while "Let computers look for AI on themselves" is on), then the agents whose client said that it can shut every tool of theirs off. `not_for` names the
  projects whose routing rules keep their text from this writer (no cloud, computers, limits); one that none of the projects allows is left out.
- text_run_start(owner, sender, kind, prompt, writer, projects, shape, link, extra): gives it to exactly that writer. projects: every project whose text is
  in the prompt ('' for what belongs to none), so the rules can be asked, here and once more when the computer takes it (text_claimed): a rule or a
  membership that changed in between ends it, and the computer is not told to go on.
- text_run_result(id) and text_run_stop(id): the caller has made sure whose it is.
- TEXT_DONE[kind] = fn(c, run, text): called once for every run: in the reply's own transaction, or, when it ends without one (text '', run['state'] is failed
  or stopped and run['why'] says why), by whoever ends it here or by text_settle. A quick task can also be ended where nobody knows of text runs (a computer that
  says no, a Stop that its client carried out, a withdrawal, a revoked key, a person who left), so who shows runs calls text_look first.
- The kept prompt begins with TEXT_LINE, which a claim takes off (text_body): given out as an ordinary task all the same, by a hub put back to an older version,
  a client from aihub-1.96.0 refuses it and an agent that reads it is told to leave it. An agent never gets one over MCP either (text_no_agent).

owner: a person's id, '' for the hub's own account. sender: who asks, 'web' for the portal or the key of the person's own page: it decides which projects
may be in it and which computers it can go to (a co-owner in the portal is owner=their id, sender='web').
Nothing here starts by itself, picks a writer or puts an answer anywhere. New tables only; plain SQL (SQLite and PostgreSQL)."""
import json, re, time
from hubstore.db import connect
from hubstore.formats import _info, _pc
from hubstore.holds import RT_GONE
from hubstore.lookups import _key_person, _multi_user, _pc_clients, _pc_name
from hubstore.settings import NAME_RE

TEXT_CLIENT=(1,96); TEXT_KINDS=('answer','session','pick','write_up','lead','experiment','first_plan'); TEXT_AGENTS=('claude','codex','opencode')
TEXT_PROMPT=18000; TEXT_ANSWER=8000; TEXT_DAY=60
TEXT_LATE=600    # seconds after a computer took one: its own limit is six minutes, so it is not coming any more
TEXT_WAIT=900    # seconds nobody took one
TEXT_MODELS=12   # models of one service or agent on one computer that are offered
TEXT_DONE={}
TEXT_TUNE=(1,103)   # hub 1.324.0: the client that gives a model service here its temperature and seed (extra.tune), for an experiment
TEXT_UNKNOWN='?'   # among the projects a text is from: nobody can say any more which one (text_whose), so it stays on the person's own computer
TEXT_LINE='[AI Hub text run] This is only for a model with no tools, given out by AI Hub 1.252.0 or newer. If you are an agent with tools, leave this task: answer that you cannot do it.'   # the same in client/aihubclient/text_runs.py
_HALF=re.compile('['+chr(0xd800)+'-'+chr(0xdfff)+chr(0)+']')
_PASSED_ON=re.compile(r'(?i)[:-]cloud$')   # a model Ollama lists but sends to a cloud: it would not stay on the computer
_NO_WRITER=re.compile(r'(?i)embed|rerank|whisper|(?:^|[/_-])bge-')   # models that write no text
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS text_runs(handoff TEXT PRIMARY KEY,kind TEXT NOT NULL,owner TEXT NOT NULL DEFAULT '',projects TEXT NOT NULL DEFAULT '[]',agent TEXT NOT NULL,
  model TEXT NOT NULL DEFAULT '',cloud INTEGER NOT NULL DEFAULT 1,shape TEXT NOT NULL DEFAULT '',extra TEXT NOT NULL DEFAULT '',created REAL NOT NULL,told INTEGER NOT NULL DEFAULT 0);
 CREATE INDEX IF NOT EXISTS text_runs_owner ON text_runs(owner,created);
 CREATE TABLE IF NOT EXISTS text_agents(device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,agent TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(device,agent));
 ''')
def text_clean(text): return _HALF.sub(chr(0xfffd),text)
def text_body(prompt): return prompt[len(TEXT_LINE)+2:] if prompt.startswith(TEXT_LINE+'\n\n') else prompt

# ---- who can write ----
def text_agents_saved(c,device_id,agents,now):
 """hubstore/agent_catalog.py: which of the agents a computer reports can write a text with its tools shut off, by its client's own look."""
 c.execute('DELETE FROM text_agents WHERE device=?',(device_id,))
 for a in TEXT_AGENTS:
  if isinstance(agents.get(a),dict) and agents[a].get('text') is True: c.execute('INSERT INTO text_agents(device,agent,at) VALUES(?,?,?)',(device_id,a,now))
def text_scope(c,owner,sender):
 """The projects whose text may be in it, or None for all: the portal's, or a person's own (what their key may read, as long as they are on the hub)."""
 from hubstore.access import _readable
 from hubstore.users import _projects_of
 if sender in ('','web'): return None
 if not owner: return _readable(c,sender)
 r=c.execute('SELECT * FROM users WHERE id=?',(owner,)).fetchone()
 if not r or r['disabled'] or not _multi_user(c): return set()
 mine=_projects_of(c,dict(r)); key=_readable(c,sender) if _key_person(c,sender)==owner else None
 return mine if key is None else mine&key
def _why(c,w,project,now):
 """Why the routing rules keep a project's text ('' for what belongs to none: the hub's own rules) from this writer, or ''."""
 from hubstore import route_rules as rr
 if project==TEXT_UNKNOWN:
  if not w['local']: return 'nobody can say any more which project it is from, so it stays on your own computer'
  project=''
 hub,proj=rr._read(c,'hub'),rr._read(c,'project:'+project) if project else rr._blank(); rules,_=rr.effective(hub,proj)
 why=rr.judge(dict(rules,caps={},roles={}),{},'simple',dict(id='',agent=w['agent'],model=w['model'],machine=w['computer'],destination='local' if w['local'] else 'cloud',paused=rr._paused(c,w['computer'])))
 return why or ('' if w['local'] else rr._caps(c,project,'simple',hub,proj,rules,now))   # a model of one's own costs nothing: the caps are for the others
def _writers(c,owner,sender,now,every=False):
 """Every (computer, agent, model) that could write for this person now; `device`: the key it goes to. every: each model of Claude Code and Codex by its name too
 (hub 1.324.0, for an experiment that compares them), not only the one the agent takes by itself."""
 from hubstore.agent_catalog import _catalog
 from hubstore.inbox import _inbox_allows
 from hubstore.prompt_handoffs import LISTEN_MINUTES, _client_version, _routing
 from hubstore.setup_discovery import destination
 from hubstore.setup_found import _look_on, found_by_key
 from hubstore import setup_models
 from hubstore.task_routing import keys_at_work, keys_that_take
 doing=keys_at_work(c); takes=keys_that_take(c,now)   # 1.323.0
 good=lambda k: (k not in doing,k in takes,seen[k])   # not one that deploys now, nor one whose tasks are switched off
 _routing(); person='' if sender in ('','web') else owner; multi=_multi_user(c); out={}
 seen={r[0]:r[1] for r in c.execute('SELECT device,seen FROM routing_seen WHERE seen>=?',(now-LISTEN_MINUTES*60,))}
 found=found_by_key(c,now) if _look_on(c) else {}; catalog=_catalog(c); able={}
 for r in c.execute('SELECT device,agent FROM text_agents'): able.setdefault(r[0],set()).add(r[1])
 for r in c.execute("SELECT id,label,info,fingerprint,expires FROM tokens WHERE substr(id,1,3) NOT IN ('oc_','ps_')").fetchall():
  k=r['id']; v=_client_version(_info(r['info']).get('client',''))
  if k not in seen or not v or v<TEXT_CLIENT or (r['expires'] and r['expires']<=now) or ((multi or person) and _key_person(c,k)!=person) or not _inbox_allows(c,k,sender or 'web'): continue
  pc=_pc(r['fingerprint']) if r['fingerprint'] else k; name=_pc_name(_pc_clients(c,pc),pc) if r['fingerprint'] else r['label']
  def add(agent,agent_name,model,local,label):
   key=(pc,agent,model)
   if key not in out or good(k)>good(out[key]['device']): out[key]=dict(id='|'.join(key),computer=pc,name=name,agent=agent,agent_name=agent_name,model=model,local=local,label=label,tunes=agent not in TEXT_AGENTS and v>=TEXT_TUNE,device=k)
  f=found.get(k); paused=setup_models.limits_for_device(c,k)['paused']
  if f and not f['stale'] and not paused:
   for s in f.get('services') or []:
    for m in [m for m in s.get('models') or [] if not _PASSED_ON.search(m) and not _NO_WRITER.search(m)][:TEXT_MODELS]: add(s['kind'],s['kind'],m,True,f'{m} on {name} (stays on that computer)')
  for a in sorted(able.get(k,())):
   have=(catalog.get(k) or {}).get(a)
   if not have: continue
   an=have['name'] or a
   if a!='opencode':
    add(a,an,'',False,f'{an} on {name} (uses your plan)')
    if every:
     for m in [m for m in have['models'] if not _NO_WRITER.search(m)][:TEXT_MODELS]: add(a,an,m,False,f'{m} with {an} on {name} (uses your plan)')
    continue
   ms=[m for m in have['models'] if not _NO_WRITER.search(m)]; own=[m for m in ms if destination(a,m)=='local' and not _PASSED_ON.search(m)]
   if not paused:
    for m in own[:TEXT_MODELS]: add(a,an,m,True,f'{m} with {an} on {name} (a model of your own)')
   for m in [m for m in ms if m not in own][:TEXT_MODELS]: add(a,an,m,False,f'{m} with {an} on {name} (an online service)')
 return sorted(out.values(),key=lambda w:(not w['local'],w['agent']=='opencode',w['name'].casefold(),w['agent'],w['model']))
def _asked(projects):
 if not isinstance(projects,(list,tuple,set)) or any(not isinstance(p,str) for p in projects): raise ValueError('projects: a list of project ids')
 return sorted(set(projects))
def text_run_writers(owner,projects=(),*,sender,every=False):
 """Who can write for this person now, models of their own first: [{id, computer, name, agent, agent_name, model, local, label, not_for}]. projects: whose text
 it would read ('' for what belongs to none). not_for: {project: why} for those the routing rules keep from this writer; one that may read none of them
 is left out. A computer that is not listening, or whose client is older than aihub-1.96.0, is not in the list. every: see _writers."""
 projects=_asked(projects) or ['']; now=time.time(); out=[]
 with connect() as c:
  for w in _writers(c,owner,sender,now,every):
   no={p:why for p in projects for why in [_why(c,w,p,now)] if why}
   if len(no)==len(projects): continue
   out.append(dict({k:v for k,v in w.items() if k!='device'},not_for=no))
 return out

# ---- starting, stopping, reading ----
def _run(c,id):
 r=c.execute('SELECT * FROM text_runs WHERE handoff=?',(id,)).fetchone() if isinstance(id,str) else None
 return dict(r,projects=json.loads(r['projects']),extra=json.loads(r['extra']) if r['extra'] else {}) if r else None
def text_run_start(c_owner,sender,kind,prompt,writer,projects,shape='',link=None,extra=None):
 """Give a text to exactly this writer ({computer, agent, model} from text_run_writers) and return {id}. ValueError says why not. projects: see above; every
 one of them must allow the writer. shape: '' (words) or 'json' (a model service is asked for JSON; the prompt says so too). extra: a small dict that the
 client gets beside the text (text_run.extra). link(c, id) runs in the transaction that makes it. One at a time per person and kind, 60 a day per person."""
 from hubstore.guardrails import stopped_now
 from hubstore.prompt_handoffs import prompt_new
 sender=sender or 'web'
 if kind not in TEXT_KINDS: raise ValueError('kind is '+', '.join(TEXT_KINDS[:-1])+' or '+TEXT_KINDS[-1])
 if shape not in ('','json'): raise ValueError('shape is empty or json')
 if not isinstance(c_owner,str) or not isinstance(prompt,str) or not prompt.strip(): raise ValueError('There is no text to send')
 prompt=text_clean(prompt)
 if len(prompt)>TEXT_PROMPT: raise ValueError(f'The text is limited to {TEXT_PROMPT} characters')
 if not isinstance(writer,dict) or any(not isinstance(writer.get(k,''),str) for k in ('computer','agent','model')): raise ValueError('writer is {computer, agent, model}')
 extra=json.dumps(extra,ensure_ascii=False) if extra else ''
 if len(extra)>2000: raise ValueError('extra is a small dict')
 projects=_asked(projects)
 if not projects: raise ValueError('projects: whose text this is ([\'\'] for what belongs to none)')
 if stopped_now(): raise ValueError('Every agent is stopped (Settings, Security): nothing can write now')
 def pick(c,now):
  w=next((w for w in _writers(c,c_owner,sender,now,kind=='experiment') if (w['computer'],w['agent'],w['model'])==(writer.get('computer'),writer.get('agent'),writer.get('model') or '')),None)
  if not w: raise ValueError('That writer is not there now: its computer is off, or it no longer has that model. Choose another one')
  why=_barred(c,c_owner,sender,w,projects,now)
  if why: raise ValueError(why)
  return w
 with connect() as c: w=pick(c,time.time())
 def put(c,id):   # in the quick task's own transaction: two presses at once never make two
  now=time.time(); pick(c,now); text_settle(c,now)
  if kind=='lead': pass   # 1.320.0: one at a time and so many a day for each project, which its link says (hubstore/project_lead.py)
  elif c.execute("SELECT 1 FROM text_runs x JOIN prompt_handoffs h ON h.id=x.handoff WHERE x.owner=? AND x.kind=? AND h.status IN ('pending','claimed')",(c_owner,kind)).fetchone(): raise ValueError('One is being written already: wait for it, or stop it first')
  if kind not in ('lead','experiment') and c.execute("SELECT count(*) FROM text_runs WHERE owner=? AND created>? AND kind NOT IN ('lead','experiment')",(c_owner,now-86400)).fetchone()[0]>=TEXT_DAY: raise ValueError(f'That is {TEXT_DAY} in a day, the most for one person. Try again later')   # 1.324.0: an experiment has limits of its own
  c.execute('INSERT INTO text_runs(handoff,kind,owner,projects,agent,model,cloud,shape,extra,created) VALUES(?,?,?,?,?,?,?,?,?,?)',
   (id,kind,c_owner,json.dumps(projects),w['agent'],w['model'],int(not w['local']),shape,extra,now))
  if link: link(c,id)
 h=prompt_new(sender,TEXT_LINE+'\n\n'+prompt,w['device'],w['agent'] if NAME_RE.fullmatch(w['agent']) else '','',background=sender=='web',link=put)
 return dict(id=h['id'],**{k:h[k] for k in ('warnings','secrets') if h.get(k)})
def _barred(c,owner,sender,w,projects,now):
 mine=text_scope(c,owner,sender)
 for p in projects:
  r=c.execute('SELECT name FROM projects WHERE id=?',(p,)).fetchone() if p not in ('',TEXT_UNKNOWN) else None
  if p not in ('',TEXT_UNKNOWN) and (not r or (mine is not None and p not in mine)): return 'A project this text comes from is no longer there for you'
  why=_why(c,w,p,now)
  if why: return (f"The rules of {r['name']} keep its text from this writer: " if r else 'Not to this writer: ' if p else "The hub's rules keep this from that writer: ")+why
 return ''
def text_run_result(id):
 """{state: waiting, working, answered, failed or stopped, text, why} of a text run. Asking tells its computer that somebody is looking, so a Stop reaches it
 within seconds."""
 now=time.time()
 with connect() as c:
  h=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(id,)).fetchone() if _run(c,id) else None
  if not h: raise ValueError('No such text run')
  if text_look(c,now): h=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(id,)).fetchone()
  if not h: raise ValueError('No such text run')
  if h['status']=='claimed': c.execute('UPDATE board_live SET watched=? WHERE handoff=? AND watched<?',(now,id,now-5))
 return text_state(h)
def text_state(h):
 """The same from the quick task's row."""
 state={'pending':'waiting','claimed':'working','answered':'answered','cancelled':'stopped'}.get(h['status'],'failed'); reply=h['reply'] or ''
 why=''
 if state=='waiting' and h['progress']=='shown': why=h['detail'] or 'It asks on the screen of that computer first. Say yes there'
 if state=='failed': why=(reply if h['status']=='failed' else h['detail'] if h['status']=='declined' else '') or {'declined':'The computer said no','expired':'No computer took it in time'}.get(h['status'],'It did not work out')
 return dict(state=state,text='' if state!='answered' or reply==RT_GONE else reply,why='' if why==RT_GONE else why)
def text_run_stop(id):
 """Stop a run: one nobody took is withdrawn at once; one that is being written is ended on its computer within seconds, or given up here when its
 computer does not say anything. An answer that comes after that is refused."""
 import secrets
 from hubstore.talks import STOP_AGAIN
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); text_settle(c,now); run=_run(c,id); h=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(id,)).fetchone() if run else None
  if not h or h['status'] not in ('pending','claimed'): return {'stopped':True}
  live=c.execute('SELECT client,updated FROM board_live WHERE handoff=?',(id,)).fetchone()
  steer=c.execute("SELECT created FROM board_steers WHERE handoff=? AND kind='takeover' AND state IN ('waiting','sent') LIMIT 1",(id,)).fetchone()
  if h['status']=='claimed' and live and live['client'] and live['updated']>now-90 and not (steer and steer['created']<now-STOP_AGAIN):
   if not steer: c.execute("INSERT INTO board_steers(id,task,handoff,kind,text,by_who,state,created) VALUES(?,'',?,'takeover','','you','waiting',?)",('st_'+secrets.token_hex(8),id,now))
   return {'stopping':True}
  c.execute("UPDATE board_steers SET state='failed',done=? WHERE handoff=? AND state IN ('waiting','sent')",(now,id)); _over(c,run,'cancelled','Stopped',now)
 return {'stopped':True}

# ---- whose project the words of a quick task are ----
_ABOUT=re.compile(r'# A message from the owner, about (?:earlier|your last) work\n\nEarlier, [^\n]*? on this computer worked in (?:(the AI Hub project )|the folder |this computer)([^\n]*)')   # hubstore/talks.py _about_lead, hubstore/agent_status.py _reply_prompt
TEXT_HEAD=6000   # characters of a prompt that say so: a question may have 4,000
def _words_from(c,id,prompt,how='',owner=None):
 """Whose project the words of this one quick task are, see text_whose."""
 if how=='go_on':   # the answer to a session's question
  import hubstore.agent_asks   # noqa: F401  (its table)
  a=c.execute('SELECT project FROM agent_asks WHERE handoff=?',(id,)).fetchone(); return a[0] if a else None
 if how not in ('','new'): return None   # what came before it is gone
 gone=not prompt or prompt==RT_GONE
 if gone or prompt.startswith('AI Hub automation recipe "'):
  import hubstore.recipes   # noqa: F401
  r=c.execute('SELECT x.project FROM recipe_runs n JOIN recipes x ON x.routine=n.routine WHERE n.handoff=?',(id,)).fetchone(); return r[0] if r else None
 if prompt.startswith('# A message from the owner, about '):
  m=_ABOUT.match(prompt); ids=set(re.findall(r'\(id ([^()\s]+)\)',m.group(2))) if m and m.group(1) else set()   # a project's name may hold such words too: then nobody knows
  return ids.pop() if len(ids)==1 else '' if m and not m.group(1) else None
 if prompt.startswith('I asked the hub: ') and '\n\nIt answered:\n> ' in prompt:   # Go on in Talk, under an answer (static/js/hub-answers.js): it is from its sources
  q=prompt[len('I asked the hub: '):].partition('\n\nIt answered:\n> ')[0]; got=set(); had=False
  for a in c.execute("SELECT marks FROM hub_answers WHERE question=? AND text<>''"+('' if owner is None else ' AND owner=?'),(q,*(() if owner is None else (owner,)))).fetchall(): had=True; got|=set(json.loads(a[0]).get('projects',[]))-{''}
  return None if not had or len(got)>1 else got.pop() if got else ''
 return ''
def text_whose(c,ids):
 """{quick task: the project its words are from, '' when they are of none, None when nobody can say any more} for these ones, the only place that says so. One
 that is a message is what its whole conversation is, since the agent knows all of it: from what an agent last did in a project or a session of one, from a
 recipe, from an answer of Ask the hub. None: the beginning went with the retention times, or it is of several projects. Who reads it treats None as a
 project that lets nothing leave the computer (TEXT_UNKNOWN), or leaves it alone."""
 from hubstore import talks   # noqa: F401  (its tables)
 out={}; talk={}; said={}; ids=list(ids); some=lambda rows: [(rows[i:i+400],','.join('?'*len(rows[i:i+400]))) for i in range(0,len(rows),400)]
 for part,marks in some(ids):
  for r in c.execute(f'SELECT h.id,x.talk,substr(h.prompt,1,{TEXT_HEAD}) AS prompt FROM prompt_handoffs h LEFT JOIN talk_turns x ON x.handoff=h.id WHERE h.id IN ({marks})',part).fetchall():
   if r['talk']: talk[r['id']]=r['talk']
   else: out[r['id']]=_words_from(c,r['id'],r['prompt'])
 for part,marks in some(sorted(set(talk.values()))):   # where each begins: its first message that is still kept, and any that began anew with nothing of before
  for r in c.execute(f"""SELECT x.talk,x.how,x.handoff,t.owner,substr(h.prompt,1,{TEXT_HEAD}) AS prompt FROM talk_turns x JOIN talks t ON t.id=x.talk LEFT JOIN prompt_handoffs h ON h.id=x.handoff
   WHERE x.talk IN ({marks}) AND (x.how IN ('new','go_on') OR x.n=(SELECT min(y.n) FROM talk_turns y WHERE y.talk=x.talk)) ORDER BY x.talk,x.n""",part).fetchall():
   p=_words_from(c,r['handoff'],r['prompt'],r['how'],r['owner']); had=said.get(r['talk'],''); said[r['talk']]=p if had=='' else had if p in ('',had) else None
 return dict(out,**{id:said.get(t) for id,t in talk.items()})

# ---- what hubstore/prompt_handoffs.py asks ----
def text_hidden(c,ids):
 """Which of these quick tasks are text runs: each has a page of its own and holds what one person may read."""
 return {r[0] for i in range(0,len(ids),400) for r in c.execute(f"SELECT handoff FROM text_runs WHERE handoff IN ({','.join('?'*len(ids[i:i+400]))})",ids[i:i+400])}
def text_not_for(c,id,device_id):
 """A text run is only for the key it was given to, and never for a client that would run it as an ordinary task, with tools."""
 from hubstore.prompt_handoffs import _client_version
 r=c.execute('SELECT h.to_device,t.info FROM text_runs x JOIN prompt_handoffs h ON h.id=x.handoff LEFT JOIN tokens t ON t.id=? WHERE x.handoff=?',(device_id,id)).fetchone()
 if not r: return False
 return r['to_device']!=device_id or (_client_version(_info(r['info'] or '').get('client','')) or (0,0))<TEXT_CLIENT
def text_no_agent(id):
 """For what agents and apps call (hubweb/mcp_tools.py): a text run is not theirs to read, take or answer, whichever key they hold."""
 if not isinstance(id,str): return
 with connect() as c:
  if c.execute('SELECT 1 FROM text_runs WHERE handoff=?',(id,)).fetchone(): raise ValueError('That is a text for a model with no tools: the AI Hub client on that computer does it by itself. Leave it')
def text_refused(id,device_id):
 """Before a computer takes one: what may no longer go to its writer ends here, with the reason, and is not given out."""
 now=time.time()
 with connect() as c:
  if not c.execute('SELECT 1 FROM text_runs WHERE handoff=?',(id,)).fetchone(): return ''
  c.execute('BEGIN IMMEDIATE'); h=c.execute("SELECT * FROM prompt_handoffs WHERE id=? AND status='pending'",(id,)).fetchone()
  why=_changed(c,_run(c,id),h,now) if h and h['to_device']==device_id else ''
  if why: _over(c,_run(c,id),'failed',why,now)
 return why
def _changed(c,run,h,now):
 r=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(h['to_device'],)).fetchone(); pc=_pc(r['fingerprint']) if r and r['fingerprint'] else h['to_device']
 return _barred(c,run['owner'],h['from_device'],dict(agent=run['agent'],model=run['model'],computer=pc,local=not run['cloud']),run['projects'],now)
def text_claimed(c,id,claiming):
 """For a claim: {agent, model, kind, shape, extra, limits} when the quick task is a text run, else None. Asked again in the claim's own transaction."""
 run=_run(c,id)
 if not run: return None
 h=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(id,)).fetchone()
 if claiming:
  why=_changed(c,run,h,time.time())
  if why: raise ValueError(why)
 out={k:run[k] for k in ('agent','model','kind','shape','extra')}
 if not run['cloud']:
  from hubstore.setup_models import limits_for_device
  out['limits']=limits_for_device(c,h['to_device'])
 return out
def text_reply(c,id,text):
 """The answer as it is kept: whole characters, at most 8,000 of them. Any other quick task's stays as it is."""
 return text_clean(text)[:TEXT_ANSWER] if c.execute('SELECT 1 FROM text_runs WHERE handoff=?',(id,)).fetchone() else text
def text_done(c,id,text,failed,now):
 """An answer came, in its own transaction. Whether this was a text run (its page shows it, so no alert goes out)."""
 run=_run(c,id)
 if not run: return False
 _tell(c,run,'' if failed else text,text if failed else '','failed' if failed else 'answered'); return True
def _tell(c,run,text,why,state):
 if c.execute('UPDATE text_runs SET told=1 WHERE handoff=? AND told=0',(run['handoff'],)).rowcount!=1: return   # once
 fn=TEXT_DONE.get(run['kind'])
 if fn: fn(c,dict(run,id=run['handoff'],state=state,why=why),text)
def _over(c,run,status,why,now):
 c.execute("UPDATE prompt_handoffs SET status=?,finished=?,detail=?,reply=?,progress='' WHERE id=? AND status IN ('pending','claimed')",(status,now,why[:500],why if status=='failed' else None,run['handoff'])); _tell(c,run,'',why,'stopped' if status=='cancelled' else 'failed')
TEXT_MOVE=60      # seconds until one that nobody took goes to another client of the same computer (1.323.0)
def _late(h,now): return (h['status']=='claimed' and (h['claimed'] or 0)<now-TEXT_LATE) or (h['status']=='pending' and h['created']<now-TEXT_WAIT)
_ENDED="SELECT x.handoff,h.* FROM text_runs x LEFT JOIN prompt_handoffs h ON h.id=x.handoff WHERE x.told=0"
def _waits(h,now): return h['status']=='pending' and now-TEXT_WAIT<h['created']<now-TEXT_MOVE and not h['progress']
def _moved(c,run,h,now):
 """1.323.0: the client it went to is busy, or takes no tasks at all: another client of the same computer with the same writer gets it."""
 w=next((w for w in _writers(c,run['owner'],h['from_device'],now,run['kind']=='experiment') if w['device']!=h['to_device'] and (w['agent'],w['model'])==(run['agent'],run['model']) and _same_pc(c,w,h['to_device'])),None)
 if w: c.execute("UPDATE prompt_handoffs SET to_device=? WHERE id=? AND status='pending'",(w['device'],h['id']))
 return bool(w)
def _same_pc(c,w,device):
 r=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(device,)).fetchone(); return bool(r and r[0] and _pc(r[0])==w['computer'])
def text_settle(c,now):
 """Inside the caller's write transaction: end what is not coming any more, and tell of every run that ended where nobody told (see TEXT_DONE)."""
 for h in c.execute(_ENDED).fetchall():
  run=_run(c,h['handoff'])
  if h['id'] is not None and _waits(h,now) and _moved(c,run,h,now): continue
  if h['id'] is None: _tell(c,run,'','It did not come back','failed')
  elif h['status'] not in ('pending','claimed'):
   got=text_state(h); _tell(c,run,got['text'],got['why'] or ('Stopped' if got['state']=='stopped' else ''),got['state'])
  elif _late(h,now): _over(c,run,'failed','The computer did not answer in time' if h['status']=='claimed' else 'The computer did not take it in time. Is it on, and its AI Hub client running?',now)
def text_look(c,now):
 """The same for who only reads: writes when there is something to say, and says whether there was."""
 if not any(h['id'] is None or h['status'] not in ('pending','claimed') or _late(h,now) or _waits(h,now) for h in c.execute(_ENDED).fetchall()): return False
 if c.in_transaction: text_settle(c,now); return True
 c.execute('BEGIN IMMEDIATE'); text_settle(c,now); c.commit(); return True
def text_tidy(c,now):
 """A run goes with its quick task (retention, holds, a person's removal)."""
 text_settle(c,now); c.execute('DELETE FROM text_runs WHERE NOT EXISTS (SELECT 1 FROM prompt_handoffs h WHERE h.id=text_runs.handoff)')
