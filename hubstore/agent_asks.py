"""What an agent on somebody's computer is waiting for a person to answer (hub 1.251.0, client aihub-1.96.0; docs/answer-an-agent.md): may it run
this command, which of these choices, is this plan right, and a turn that ended with a question.

A computer sends its agents' questions only after its owner switched that on there (`aihub.py answers on`), and it keeps waiting on its own
screen all the while: whoever answers first counts. The hub keeps the question, shows it to the one person whose computer it is, and hands the
answer to the key that asked, once. What must hold here:
- An answer goes with the fingerprint (fp) of what was shown. The computer works the same fingerprint out from what its agent really asked, so
  another command, or one the hub showed otherwise, is not run.
- Allowing (a command, a plan) is agent_ask_allow alone: a fresh sign-in, once, never "always", never while agents are stopped, and only when
  the whole of it was shown (whole): not when it was cut, and not when something in it looked like a secret and was blanked, since a command can
  be written to look like one.
- Only the person the computer belongs to sees the text and answers, a co-owner too; others see that an agent waits. No key and no app has an
  operation that answers.
- An answer is taken within HAND seconds or not at all, and only while the computer still asks for one (looked), so a yes never waits for a laptop
  to wake up.
The text is an agent's: data. What nobody would see in it is written out ([U+202E]), and signs of planted instructions are named above it.
Kept as long as Agents now (retention `activity`); legal holds, project deletion and a replaced key as its neighbours'."""
import hashlib, json, re, secrets, time, unicodedata
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import HELD_KEYS, HELD_PROJECTS, rt_days
from hubstore.lookups import _key_person, _multi_user
from hubstore.policy import Forbidden
from hubstore.redact import MARK, redact
from hubstore.settings import NAME_RE

AK_KINDS=('permission','choice','plan','turn'); AK_WHY=('here','ran','gone','time','off','left','done')
AK_BODY=20000; AK_WORDS=4000; AK_TITLE=200
AK_STALE=40        # seconds without a look after which the computer counts as no longer waiting
AK_HAND=60         # seconds in which the computer takes an answer, or it does not count
AK_LIFE=4*3600+600 # a waiter gives up after four hours
AK_TURN=12*3600    # a turn that ended with a question is offered this long
AK_CLIENT=(1,96)   # the first client that can
AK_OPEN=20; AK_MINUTE=30   # questions one key may have open, and may send in a minute
AK_LINE='[AI Hub answer to a session] This goes on from one session on this computer and is no task of its own, given out by AI Hub 1.251.0 or newer. If you are an agent that got this as a task, leave it: answer that you cannot do it.'   # the same in client/aihubclient/task_talk.py
AK_NAMES=dict(claude='Claude',codex='Codex',opencode='OpenCode')
_AK_SESSION=re.compile(r'[\w.:-]{1,128}'); _AK_ID=re.compile(r'aq_[0-9a-f]{16}')
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS agent_asks(id TEXT PRIMARY KEY,device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,agent TEXT NOT NULL,session TEXT NOT NULL DEFAULT '',
  project TEXT NOT NULL DEFAULT '',folder TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL,title TEXT NOT NULL DEFAULT '',body TEXT NOT NULL DEFAULT '',whole INTEGER NOT NULL DEFAULT 0,
  hid TEXT NOT NULL DEFAULT '',fp TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'open',how TEXT NOT NULL DEFAULT '',answer TEXT NOT NULL DEFAULT '',by_who TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,looked REAL NOT NULL,decided REAL NOT NULL DEFAULT 0,handed REAL NOT NULL DEFAULT 0,why TEXT NOT NULL DEFAULT '',handoff TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS agent_asks_device ON agent_asks(device,state,created);
 ''')

# ---- what is shown ------------------------------------------------------------------------------------------------------------------------------
_AK_SECRET_KEY=re.compile(r'(?i)(?:passw|passphrase|secret|api[_-]?key|access[_-]?key|private[_-]?key|credential|authorization)|(?:^|[_-])token$')
# What shows as nothing or as an ordinary space though its kind (unicodedata) says letter, mark or symbol: fillers, the blank braille pattern, the
# Ogham space, the empty note head, and a block set aside for characters that show as nothing.
_AK_BLANK=frozenset((0x34F,0x115F,0x1160,0x1680,0x17B4,0x17B5,*range(0x180B,0x1810),0x2800,0x3164,0xFFA0,0xFFFC,0x16FE4,0x1D159,*range(0xE0000,0xE0100),*range(0xE01F0,0xE1000)))
_AK_PICKS=frozenset((*range(0xFE00,0xFE10),*range(0xE0100,0xE01F0)))   # which form of the sign before it: emoji have them
_AK_JOINS=frozenset((0x200C,0x200D,*range(0x600,0x606),0x6DD,0x70F,0x890,0x891,0x8E2,0x110BD,0x110CD))   # what joins emoji and letters, and number signs one does see
def _ak_unseen(ch,command):
 n,kind=ord(ch),unicodedata.category(ch)
 if n in _AK_BLANK or kind in ('Cc','Cs','Zl','Zp'): return True
 if command: return kind in ('Cf','Zs','Co','Cn') or n in _AK_PICKS
 return kind=='Cf' and n not in _AK_JOINS
def ak_seen(text,command=False):
 """The text with what nobody would see in it written out, as [U+202E]. In a command that is everything that shows as nothing, as another order or
 as an ordinary space; in other texts emoji and letters keep what joins them, and odd spaces stay."""
 return re.sub(r'[^ -~\t\n]',lambda m: f'[U+{ord(m.group(0)):04X}]' if _ak_unseen(m.group(0),command) else m.group(0),text)
_AK_HALF=re.compile('['+chr(0)+chr(0xD800)+'-'+chr(0xDFFF)+']')   # half of a character, or a null: no database keeps one
def _ak_clean(v,key='',depth=0):
 """A value with secret-looking parts blanked: strings by the hub's patterns (hubstore/redact.py), and whole where their name says password or key."""
 if isinstance(v,str): return MARK if v and key and _AK_SECRET_KEY.search(key) else redact(_AK_HALF.sub(chr(0xFFFD),v))
 if depth>8: return redact(json.dumps(v,ensure_ascii=False))
 if isinstance(v,list): return [_ak_clean(x,key,depth+1) for x in v]
 if isinstance(v,dict): return {_AK_HALF.sub(chr(0xFFFD),str(k)):_ak_clean(x,str(k),depth+1) for k,x in v.items()}
 return v
def _ak_strings(v):
 if isinstance(v,str): yield v
 elif isinstance(v,list):
  for x in v: yield from _ak_strings(x)
 elif isinstance(v,dict):
  for k,x in v.items(): yield k; yield from _ak_strings(x)
def ak_fp(id,kind,agent,tool,what):
 """The fingerprint of one question as it is shown. The client works it out the same way (client/aihubclient/answers.py)."""
 return hashlib.sha256(json.dumps([id,kind,agent,tool,what],sort_keys=True,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()
# "May I run", "change" and "open" are said of the agents' own tools alone. Every other tool is named: what a connected tool calls "command" may run
# anywhere, and what it calls "description" may be the very thing it sends.
_AK_SHELLS=dict(claude=('Bash','PowerShell'),opencode=('bash',)); _AK_WEB=dict(claude=('WebFetch',),opencode=('webfetch',))
_AK_CHANGES=dict(claude=('Edit','MultiEdit','Write','NotebookEdit'),opencode=('edit','write','patch'))
def _ak_runs(agent,tool): return tool in _AK_SHELLS.get(agent,())
def _ak_known(agent,tool): return any(tool in t.get(agent,()) for t in (_AK_SHELLS,_AK_WEB,_AK_CHANGES))
def _ak_line(text,limit=AK_TITLE,command=False):
 text=str(text or '')
 return _cut(' '.join((ak_seen(re.sub(r'\r?\n|\t',' ',text),True) if command else ak_seen(text)).split()),limit-1)
def ak_title(kind,tool,what,agent='claude'):
 """What it asks, in a line that follows "asks:"."""
 w=what if isinstance(what,dict) else {}
 if kind=='permission':
  ask=lambda text: _ak_line(text,AK_TITLE-1,True)+'?'
  if _ak_runs(agent,tool) and isinstance(w.get('command'),str): return ask('may I run '+w['command'])
  file=w.get('file_path') or w.get('notebook_path') or w.get('filePath') or w.get('path')
  if tool in _AK_CHANGES.get(agent,()) and isinstance(file,str) and file: return ask('may I change '+file)
  if tool in _AK_WEB.get(agent,()) and isinstance(w.get('url'),str): return ask('may I open '+w['url'])
  m=re.fullmatch(r'mcp__(.+?)__(.+)',tool or '')
  return ask('may I use '+(f'{m.group(2)} of {m.group(1)}' if m else tool or 'a tool')+(' on '+file if isinstance(file,str) and file else ''))
 if kind=='choice':
  qs=[q for q in w.get('questions') or [] if isinstance(q,dict)]
  more=f' (and {len(qs)-1} more)' if len(qs)>1 else ''
  return _ak_line(qs[0].get('question') if qs else '',AK_TITLE-len(more))+more
 if kind=='plan':
  first=next((l.strip(' #*-') for l in str(w.get('plan') or '').splitlines() if l.strip(' #*-')),'')
  return _ak_line('is this plan right? '+first)
 return _ak_line(str(w.get('question') or ''))
def _ak_plain(kind):
 """The same without its words, for whoever may know that it waits and no more."""
 return dict(permission='asks to run a command or use a tool',choice='asks a question',plan='shows a plan',turn='ended with a question').get(kind,'waits for an answer')
_AK_LABELS=dict(command='Command',description='What the agent says it is for',file_path='File',notebook_path='File',path='Path',old_string='Takes out',new_string='Puts in',content='Writes',
 url='Address',timeout='Time limit',run_in_background='Runs in the background',dangerouslyDisableSandbox='Runs outside the sandbox')
_AK_OURS=dict(patterns='Asked for',permission='Kind of permission')   # added by OpenCode's plugin (client/opencode-plugin.js)
_AK_FIRST=('command','file_path','notebook_path','path','url')
def _ak_parts(kind,what,agent='claude',tool=''):
 """[{label, text, code}]: every part of what is asked, nothing left out. Any tool but the agent's own shell is named first, and what a tool the hub
 does not know was given stands under the names that tool gave it."""
 if kind=='permission':
  w=what if isinstance(what,dict) else {'':what}; out=[] if _ak_runs(agent,tool) else [dict(label='Tool',text=ak_seen(tool,True),code=True)]
  names=dict(_AK_LABELS if _ak_known(agent,tool) else {},**(_AK_OURS if agent=='opencode' else {}))
  for k in sorted(w,key=lambda k:(_AK_FIRST.index(k) if k in _AK_FIRST else len(_AK_FIRST))):
   v=w[k]; text=v if isinstance(v,str) else json.dumps(v,ensure_ascii=False,indent=1)
   out.append(dict(label=ak_seen(names.get(k,k),True),text=ak_seen(text,True),code=names.get(k)!=_AK_LABELS['description']))
  return out
 if kind=='plan':
  out=[dict(label='',text=ak_seen(str(what.get('plan') or '')),code=False)]
  if what.get('allowedPrompts'): out.append(dict(label='It would also like to do these without asking. Go ahead from here does not allow that: it asks when it gets there.',text=ak_seen(json.dumps(what['allowedPrompts'],ensure_ascii=False,indent=1),True),code=True))
  return out
 if kind=='turn': return [dict(label='',text=ak_seen(str(what.get('said') or what.get('question') or '')),code=False)]
 return []
def _ak_questions(what):
 out=[]
 for q in (what.get('questions') if isinstance(what,dict) else None) or []:
  if not isinstance(q,dict): continue
  out.append(dict(question=ak_seen(str(q.get('question') or '')),header=ak_seen(str(q.get('header') or '')),multi=q.get('multiSelect') is True or q.get('multiple') is True,
   options=[dict(label=ak_seen(str(o.get('label') or '')),description=ak_seen(str(o.get('description') or '')),preview=ak_seen(str(o.get('preview') or ''))) for o in q.get('options') or [] if isinstance(o,dict)]))
 return out

# ---- the computer's side ------------------------------------------------------------------------------------------------------------------------
def _ak_tidy(c,now):
 """Retention as for Agents now, except what a legal hold covers; open ones past their life end."""
 c.execute("UPDATE agent_asks SET state='expired',why='time' WHERE state IN ('open','answered') AND handed=0 AND created<?",(now-AK_TURN,))
 c.execute("UPDATE agent_asks SET state='expired',why='time' WHERE state='open' AND kind<>'turn' AND created<?",(now-AK_LIFE,))
 c.execute(f'DELETE FROM agent_asks WHERE created<? AND project NOT IN {HELD_PROJECTS} AND device NOT IN {HELD_KEYS}',(now-rt_days(c,'activity')*86400,))
def _ak_own(c,device_id,id):
 r=c.execute('SELECT * FROM agent_asks WHERE id=? AND device=?',(id,device_id)).fetchone() if isinstance(id,str) and _AK_ID.fullmatch(id) else None
 if not r: raise ValueError('No such question of this computer')
 return r
def agent_ask_open(device_id: str,agent: str,kind: str,tool: str='',what: dict | None=None,session: str='',project_id: str='',folder: str='',whole: bool=True,hid: str='',quiet: bool=False):
 """Device (client aihub-1.96.0): an agent here asks its person something: kind permission (tool and its whole input), choice (questions with their
 options), plan, or turn (its turn ended with a question). whole: whether `what` is all of it; hid says why not (long, secret, part). quiet: the
 alert does not say what it asks. Returns {id, fp, whole}: then look for the answer with agent_ask_look. Nothing changes on the computer's own screen."""
 if not isinstance(agent,str) or not NAME_RE.fullmatch(agent): raise ValueError('Invalid agent name')
 if kind not in AK_KINDS: raise ValueError('kind is one of: '+', '.join(AK_KINDS))
 if not isinstance(tool,str) or len(tool)>200: raise ValueError('tool is a short name')
 if not isinstance(what,dict) or not what: raise ValueError('what: what is asked')
 if not isinstance(session,str) or (session and not _AK_SESSION.fullmatch(session)): raise ValueError('Invalid session id')
 if not isinstance(project_id,str) or (project_id and not NAME_RE.fullmatch(project_id)): raise ValueError('Invalid project id')
 if not isinstance(folder,str) or type(whole) is not bool or type(quiet) is not bool: raise ValueError('folder is text, whole and quiet are true or false')
 folder=re.split(r'[\\/]',folder.strip())[-1][:100]
 size=len(json.dumps(what,ensure_ascii=False))
 if size>AK_BODY*2: raise ValueError(f'what: at most {AK_BODY} characters')
 clean=_ak_clean(what); hid=hid if hid in ('long','secret','part') else '' if whole else 'part'
 if clean!=what: whole=False; hid=hid or ('secret' if any(MARK in s for s in _ak_strings(clean)) else 'part')
 if any(MARK in s for s in _ak_strings(what)): whole=False; hid=hid or 'secret'
 if sum(len(s) for s in _ak_strings(clean))>AK_BODY+200: whole=False; hid=hid or 'long'
 if kind=='choice':
  qs=_ak_questions(clean)
  if not 1<=len(qs)<=10 or any(len(q['options'])>20 or not q['question'].strip() for q in qs): raise ValueError('choice: one to ten questions, each with its options')
 now=time.time(); id='aq_'+secrets.token_hex(8); title=ak_title(kind,tool,clean,agent); fp=ak_fp(id,kind,agent,tool,clean)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _ak_tidy(c,now)
  if c.execute('SELECT count(*) FROM agent_asks WHERE device=? AND created>?',(device_id,now-60)).fetchone()[0]>=AK_MINUTE: raise ValueError('Too many questions in a minute: answer this one on the computer')
  if session: c.execute("UPDATE agent_asks SET state='closed',why='left' WHERE device=? AND agent=? AND session=? AND kind='turn' AND state='open'",(device_id,agent,session))
  extra=[r[0] for r in c.execute("SELECT id FROM agent_asks WHERE device=? AND state='open' ORDER BY created DESC LIMIT 100 OFFSET ?",(device_id,AK_OPEN-1)).fetchall()]
  c.executemany("UPDATE agent_asks SET state='expired',why='left' WHERE id=?",[(x,) for x in extra])
  c.execute('INSERT INTO agent_asks(id,device,agent,session,project,folder,kind,title,body,whole,hid,fp,created,looked) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
   (id,device_id,agent,session,project_id,folder,kind,title,json.dumps(dict(tool=tool,what=clean),ensure_ascii=False),int(whole),'' if whole else hid,fp,now,now))
 from hubstore.notify_events import alert_ask
 alert_ask(device_id,id,agent,session,project_id,folder,kind,'' if quiet else title)
 return dict(id=id,fp=fp,whole=whole)
def agent_ask_look(device_id: str,id: str):
 """Device: whether there is an answer to a question this key asked: {state, fp} and, once, {answer: {how, choices, words}}. The computer calls this
 every few seconds while it waits; when it stops calling, no answer is taken any more."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_ak_own(c,device_id,id)
  if r['state']=='answered' and not r['handed'] and r['how']!='go_on':   # that one is a quick task: nobody looks for it here
   if r['decided']<now-AK_HAND:
    c.execute("UPDATE agent_asks SET state='expired',why='gone' WHERE id=?",(id,)); return dict(state='expired',fp=r['fp'])
   why=_ak_stopped(c,device_id) if r['how']=='allow' else ''
   if why:
    c.execute("UPDATE agent_asks SET state='closed',why='off' WHERE id=?",(id,)); return dict(state='closed',fp=r['fp'])
   c.execute('UPDATE agent_asks SET handed=?,looked=? WHERE id=?',(now,now,id))
   return dict(state='answered',fp=r['fp'],answer=dict(json.loads(r['answer'] or '{}'),how=r['how']))
  if r['state']=='open': c.execute('UPDATE agent_asks SET looked=? WHERE id=?',(now,id))
  return dict(state=r['state'],fp=r['fp'])
def agent_ask_close(device_id: str,id: str,why: str='here'):
 """Device: this question no longer waits: why is here (answered on the computer), gone (the agent ended), time, off (switched off there), left
 (the agent went on, or could not use the answer) or done (the answer was given to the agent). After an answer from here was taken: here, left or
 gone say that it did not count, and ran that what got a no from here ran all the same, since somebody had allowed it there before. The page and
 the audit trail say so then."""
 if why not in AK_WHY: raise ValueError('why is one of: '+', '.join(AK_WHY))
 late=None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_ak_own(c,device_id,id)
  if r['state']=='open' or (r['state']=='answered' and not r['handed']): c.execute("UPDATE agent_asks SET state='closed',why=? WHERE id=?",(why,id))
  elif r['state']=='answered' and why!='done' and r['why']!=why and (r['how']=='deny' if why=='ran' else not r['why']):   # a correction, at most two for a question
   c.execute('UPDATE agent_asks SET why=?,looked=? WHERE id=?',(why,time.time(),id)); late=dict(_ak_done(c,r,r['how']))
 if late:
  from hubstore.audit_trail import audit_trail_record
  audit_trail_record('agent_ask_overtaken',key=device_id,target=id,project=late['project'],session=late['session'],agent=late['agent'],via='hub',
   detail=dict(on=late['computer'],answer=r['how'],why='it ran: somebody had allowed it on the computer before' if why=='ran' else 'the answer did not count',**({'was':late['was']} if late.get('was') else {})))
 return {'saved':True}

def ak_body(prompt):
 """A quick task's words without the line that an answer to a session is kept with. Given out as an ordinary task all the same, by a hub put back to an
 older version, a client from aihub-1.96.0 refuses it by that line and an agent that reads it is told to leave it."""
 return prompt[len(AK_LINE)+2:] if prompt and prompt.startswith(AK_LINE+'\n\n') else prompt

# ---- the person's side --------------------------------------------------------------------------------------------------------------------------
def _ak_stopped(c,device):
 """Why nothing may be allowed for this key now, or ''."""
 from hubstore.guardrails import _stop, key_own_pause
 if _stop(c): return 'Agents are stopped on this hub (Settings, Security, Agent guardrails). Nothing was allowed.'
 return 'This computer\'s key is paused on the hub (Settings, Security, Agent guardrails). Nothing was allowed.' if key_own_pause(c,device) else ''
def _ak_computer(c,device):
 from hubstore.talks import _place_name
 return _place_name(c,device)
def _ak_state(r,now):
 """open, away (the computer stopped asking), sent (answered, on its way), taken (the computer has it), closed or expired."""
 if r['state']=='open': return 'open' if r['kind']=='turn' or r['looked']>=now-AK_STALE else 'away'
 if r['state']=='answered': return 'taken' if r['handed'] else 'sent' if r['decided']>=now-AK_HAND or r['how']=='go_on' else 'expired'   # go_on: a quick task, which waits longer
 return r['state']
def _ak_view(c,r,who,now,names,full=False):
 person=_key_person(c,r['device']); mine=person==who
 if r['device'] not in names: names[r['device']]=_ak_computer(c,r['device'])
 out=dict(id=r['id'],client=r['device'],computer=names[r['device']],agent=r['agent'],session=r['session'],kind=r['kind'],created=r['created'],state=_ak_state(r,now),mine=mine)
 if not mine:   # it waits, and whose it is: no words, no answer
  p=c.execute('SELECT name FROM users WHERE id=?',(person,)).fetchone() if person else None
  return dict(out,person=p['name'] if p else 'The hub account',title=_ak_plain(r['kind']))
 p=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone() if r['project'] else None
 out.update(title=r['title'],project=r['project'] if p else '',project_name=p['name'] if p else '',folder=r['folder'],fp=r['fp'],how=r['how'],decided=r['decided'],why=r['why'])
 if r['handoff']:
  t=c.execute('SELECT talk FROM talk_turns WHERE handoff=?',(r['handoff'],)).fetchone(); out['talk']=t[0] if t else ''
 if not full: return out
 from hubstore.planted_marks import planted_look, _pm_words
 b=json.loads(r['body']); what=b['what']
 found=planted_look(c,[('','\n'.join(_ak_strings(what)))],'handoff')
 stopped=_ak_stopped(c,r['device']) if r['kind'] in ('permission','plan') else ''
 return dict(out,tool=ak_seen(b['tool'],True),whole=bool(r['whole']),hid=r['hid'],stopped=stopped,run=r['kind']=='permission' and _ak_runs(r['agent'],b['tool']),parts=_ak_parts(r['kind'],what,r['agent'],b['tool']),**(dict(questions=_ak_questions(what)) if r['kind']=='choice' else {}),
  **(dict(caution=_pm_words(found)) if found else {}))
def agent_asks_list(who):
 """The questions waiting now for this person ('' for the hub's own account), newest first, those answered in the last minutes, and that other
 people's agents wait (their names, no words). `on`: per client key of yours, the agents whose questions its computer sends; `old`: those of your
 keys whose client cannot do that yet."""
 from hubstore.prompt_handoffs import _client_version
 now=time.time(); names={}
 with connect() as c:
  rows=c.execute("SELECT * FROM agent_asks WHERE (state='open' AND (kind='turn' OR looked>=?)) OR (state='answered' AND (decided>=? OR (why<>'' AND looked>=?))) OR (state IN ('closed','expired') AND looked>=?) ORDER BY created DESC LIMIT 200",
   (now-600,now-600,now-600,now-120)).fetchall()
  out=[_ak_view(c,r,who,now,names) for r in rows]
  out=[r for r in out if r['mine'] or r['state']=='open']
  if who and not _multi_user(c): out=[r for r in out if r['mine']]
  on={}; old=[]
  for k in c.execute("SELECT id,info FROM tokens WHERE substr(id,1,3) NOT IN ('oc_','ps_')").fetchall():
   if _key_person(c,k['id'])!=who: continue
   try: info=json.loads(k['info'] or '{}')
   except ValueError: info={}
   if isinstance(info,dict) and info.get('client'): on[k['id']]=[a for a in str(info.get('answers') or '').split(',') if a][:10]
   v=_client_version(info.get('client')) if isinstance(info,dict) and isinstance(info.get('client'),str) else None
   if v and v<AK_CLIENT: old.append(k['id'])
 return dict(rows=out,on=on,old=old)
def _ak_mine(c,who,id):
 r=c.execute('SELECT * FROM agent_asks WHERE id=?',(id,)).fetchone() if isinstance(id,str) and _AK_ID.fullmatch(id) else None
 if not r: raise ValueError('That question is no longer here')
 if _key_person(c,r['device'])!=who: raise Forbidden('That is not yours to answer: only the person whose computer it is can')
 return r
def agent_ask_get(who,id):
 """One question of yours, whole: its parts, whether it may be allowed from here (whole, stopped), and signs of planted instructions (caution)."""
 with connect() as c: return _ak_view(c,_ak_mine(c,who,id),who,time.time(),{},full=True)
def _ak_open(c,who,id,fp,now):
 """The question, if it can still be answered as it was shown."""
 r=_ak_mine(c,who,id)
 if not isinstance(fp,str) or fp!=r['fp']: raise ValueError('That is not what was shown to you: look at the question again')
 state=_ak_state(r,now)
 if state=='away': raise ValueError('That computer stopped waiting, so nothing was sent. The question is still on its screen')
 if state in ('sent','taken'): raise ValueError('That was answered already')
 if state!='open': raise ValueError('Answered on the computer' if r['why']=='here' else 'That question no longer waits')
 return r
def _ak_say(c,r,how,answer,who,now,handoff=''):
 if c.execute("UPDATE agent_asks SET state='answered',how=?,answer=?,by_who=?,decided=?,handoff=? WHERE id=? AND state='open'",(how,json.dumps(answer,ensure_ascii=False),who,now,handoff,r['id'])).rowcount!=1:
  raise ValueError('That was answered already')
def _ak_done(c,r,how):   # for the audit trail (hubweb/audit_web.py): whose agent, and for a command what
 return dict(id=r['id'],status=how,project=r['project'],session=r['session'],agent=r['agent'],computer=_ak_computer(c,r['device']),**({'was':r['title'][:120]} if r['kind']=='permission' else {}))
def _ak_words(words):
 if not isinstance(words,str): raise ValueError('words must be text')
 words=_AK_HALF.sub(chr(0xFFFD),words.replace('\r\n','\n')).strip()
 if len(words)>AK_WORDS: raise ValueError(f'At most {AK_WORDS} characters')
 return words
def agent_ask_allow(who,id,fp):
 """Allow the one command, or the plan, that was shown, once. The caller made sure of a fresh sign-in."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_ak_open(c,who,id,fp,now)
  if r['kind'] not in ('permission','plan'): raise ValueError('That question takes an answer, not a yes')
  if not r['whole']: raise ValueError({'long':'It is too long to show whole here','secret':'Part of it looks like a secret and is not shown here'}.get(r['hid'],'Not all of it could be shown here')+': answer it on the computer')
  why=_ak_stopped(c,r['device'])
  if why: raise Forbidden(why)
  _ak_say(c,r,'allow',{},who,now); return _ak_done(c,r,'allow')
def agent_ask_answer(who,sender,id,fp,action,choices=None,words=''):
 """Answer what was shown without allowing anything: deny (a command or a plan; words: what to do instead), answer (choices: for each question
 {pick: [numbers], own: 'your own words'}), go_on (a turn that ended with a question; words: your answer) or dismiss (that one stops being offered)."""
 words=_ak_words(words); now=time.time()
 if action not in ('deny','answer','go_on','dismiss'): raise ValueError('action is deny, answer, go_on or dismiss')
 if action=='go_on': return _ak_go_on(who,sender,id,fp,words)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_ak_open(c,who,id,fp,now)
  if action=='dismiss':
   if r['kind']!='turn': raise ValueError('That question waits on the computer: answer it, or leave it')
   c.execute("UPDATE agent_asks SET state='closed',why='left',by_who=?,decided=? WHERE id=?",(who,now,id)); return _ak_done(c,r,'dismiss')
  if action=='deny':
   if r['kind'] not in ('permission','plan'): raise ValueError('That question takes an answer, not a no')
   _ak_say(c,r,'deny',dict(words=words),who,now); return _ak_done(c,r,'deny')
  if r['kind']!='choice': raise ValueError('That question has no choices')
  qs=_ak_questions(json.loads(r['body'])['what'])
  if not isinstance(choices,list) or len(choices)!=len(qs): raise ValueError('choices: one answer for each question')
  out=[]
  for q,a in zip(qs,choices):
   pick=a.get('pick') if isinstance(a,dict) else None; own=_ak_words(a.get('own') or '') if isinstance(a,dict) else ''
   pick=[] if pick is None else pick
   if not isinstance(pick,list) or any(type(x) is not int or not 0<=x<len(q['options']) for x in pick) or len(set(pick))!=len(pick): raise ValueError('pick: the numbers of the choices, from 0')
   if not pick and not own: raise ValueError('Answer every question first')
   if not q['multi'] and len(pick)+bool(own)>1: raise ValueError('That question takes one answer')
   out.append(dict(pick=pick,own=own))
  _ak_say(c,r,'answer',dict(choices=out),who,now); return _ak_done(c,r,'answer')
def _ak_go_on(who,sender,id,fp,words):
 """A turn that ended with a question: the words go on in a copy of that session on its computer, as a conversation (hubstore/talks.py)."""
 if not words: raise ValueError('Write your answer first')
 now=time.time()
 with connect() as c:
  r=dict(_ak_open(c,who,id,fp,now))
  if r['kind']!='turn': raise ValueError('That question waits on the computer: answer it above')
  row=c.execute('SELECT state FROM agent_status WHERE device=? AND agent=? AND session=?',(r['device'],r['agent'],r['session'])).fetchone()
  if row and row['state']!='stopped': raise ValueError('That agent is at work again on its computer, so nothing was sent')
 from hubstore.talks import talk_send
 def link(c,handoff): _ak_say(c,_ak_open(c,who,id,fp,time.time()),'go_on',{},who,now,handoff)
 got=talk_send(who,sender,words,to=r['device'],agent=r['agent'],go_on=link)
 with connect() as c: return dict(_ak_done(c,r,'go_on'),talk=got['id'],**{k:got[k] for k in ('warning','note','warnings') if got.get(k)})
def agent_ask_goes_on(c,handoff,taken=False):
 """For the claim of such a message: ({agent, session, id: the question it answers}, '') or (None, why it may not go on). An answer goes to its own
 question or to none: not once that session went on, asked something else, or the question was deleted. taken: the computer has it now."""
 r=c.execute('SELECT * FROM agent_asks WHERE handoff=?',(handoff,)).fetchone()
 if not r: return None,'The question you answered was deleted meanwhile, so nothing was run.'
 if r['state']!='answered': return None,'Your answer waited too long, so nothing was run.' if r['why']=='time' else 'That session went on at the computer before your answer got there, so nothing was run.'
 if c.execute('SELECT 1 FROM agent_asks WHERE device=? AND agent=? AND session=? AND id<>? AND created>=?',(r['device'],r['agent'],r['session'],r['id'],r['created'])).fetchone():
  return None,'That session asked something else since, so your answer was not given to it and nothing was run.'
 if taken and not r['handed']: c.execute('UPDATE agent_asks SET handed=? WHERE id=?',(time.time(),r['id']))
 return dict(agent=r['agent'],session=r['session'],id=r['id']),''
