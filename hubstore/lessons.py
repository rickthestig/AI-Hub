"""The lessons loop (hub 1.119.0; docs/lessons.md): what reviews keep asking agents to fix comes back as an offer to keep it, so agents stop
repeating the same mistakes.

- Where offers come from: every FIX from a board review (a task's own review and the leader's review of a whole item, through
  board._send_back), your own fix sent with board_task_fix, and, only when that source is ticked, the report of a failed try. The notes are
  redacted (hubstore/redact.py) and cut before they are kept.
- An offer is a suggested lesson: a name, a short text, and where it would go: a memory of the task's project (the default), a hub-wide
  memory, or a "Lessons from reviews" section added to a skill in the hub's skill store (the skill that fits the work best is suggested).
  A fix that reads like an open offer in the same project (most of its words shared) joins that offer instead of making another (a person's own
  words, source person, only when they say the very same: "always" and "never" share all their other words), and the
  offer counts how often it was seen, with up to LS_EXAMPLES examples. A fix like one you declined stays declined; one like a lesson you kept
  is counted on that lesson ("seen again"), which says the lesson is not working yet.
- A person decides: on the Board, Lessons (accept as it is, edit then accept, or decline) or in Approvals (kind lesson: approve keeps it as
  suggested). Nothing becomes a memory or a skill change by itself unless the setting auto says so: off (the default), project_memories
  (an offer seen min_seen times or more becomes a memory of its project) or memories_and_skills (also hub-wide memories and skill changes).
  Accepting saves through memory_save and skill_publish as the portal (author web), so the secret checks and the skill store's own rules
  apply as they do to any save.
- Closing the loop: with in_prompts on (the default), the lessons a person kept for a project (the memory's current text, so an edit or a
  delete there counts) are named in the board's work prompts and review prompts for that project, up to LS_PROMPT_MAX of them.
- Alerts: the opt-in event lessons ("A lesson from a board review waits for you") when a new offer is ready; names and counts only.
- Rules (hub 1.263.0): what a person writes in a review of a change (Request changes, notes on lines; hubstore/review_words.py says which sentences) is an
  offer of source person, to keep as a rule for agents in that project (target rule: a decision, hubstore/decision_memory.py). Any lesson of a project can be kept as
  one. A rule is never kept by itself. An offer from an agent's review waits for you once it was asked for twice (min_seen), unless the setting was saved
  before; your own words count at once. The ones seen too few times are listed apart (`once`).
- Offers not decided in LS_EXPIRE_DAYS expire; at most LS_OPEN_MAX wait at once (the oldest expires first). New table only; plain SQL."""
import json, re, secrets, time
from hubstore.approvals import _gone, approvals_decider, approvals_source
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.redact import redact
from hubstore import board_skills
from hubstore.undo import undo_keep, undo_kind

LS_META='board_lessons'
LS_DEFAULTS=dict(on=True,auto='off',review=True,owner=True,person=True,failure=False,in_prompts=True,min_seen=2)   # min_seen: 1 before 1.263.0
LS_AUTO=('off','project_memories','memories_and_skills')
LS_SOURCES=('review','owner','person','failure')
LS_OWN=('owner','person')   # a person's own words: ready at once, however often a review must ask
LS_TARGETS=('memory','hub_memory','skill')
LS_CHOICES=LS_TARGETS+('rule',)   # 1.263.0: a rule is a person's choice, so auto never takes it
_LS_READY="(seen>=? OR source IN ('owner','person'))"
LS_MIN_SEEN=(1,5)
LS_OPEN_MAX=50; LS_EXPIRE_DAYS=30; LS_DECLINED_DAYS=90; LS_EXAMPLES=5
LS_NOTES_MAX=2000; LS_TEXT_MAX=1200; LS_NAME_MAX=120; LS_SIMILAR=0.5
LS_PROMPT_MAX=8; LS_PROMPT_CHARS=2500
LS_SECTION='## Lessons from reviews'
LS_SAVING_FOR=600   # an accept that never finished (the hub stopped) lets the offer be decided again after this many seconds
_WORD=re.compile(r'[a-z][a-z0-9_-]{3,}')
_BULLET=re.compile(r'^\s*(?!\*\*\w)(?:[-*'+chr(0x2022)+r']|\d{1,2}[.):])\s*')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_lessons(id TEXT PRIMARY KEY,project TEXT NOT NULL DEFAULT '',task TEXT NOT NULL DEFAULT '',source TEXT NOT NULL,
  who TEXT NOT NULL DEFAULT '',title TEXT NOT NULL DEFAULT '',notes TEXT NOT NULL DEFAULT '',name TEXT NOT NULL DEFAULT '',text TEXT NOT NULL DEFAULT '',
  target TEXT NOT NULL DEFAULT 'memory',skill TEXT NOT NULL DEFAULT '',words TEXT NOT NULL DEFAULT '',seen INTEGER NOT NULL DEFAULT 1,
  again INTEGER NOT NULL DEFAULT 0,examples TEXT NOT NULL DEFAULT '[]',state TEXT NOT NULL DEFAULT 'offered',at REAL NOT NULL,last REAL NOT NULL,
  alerted INTEGER NOT NULL DEFAULT 0,decided REAL,decided_by TEXT NOT NULL DEFAULT '',result TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS board_lessons_state ON board_lessons(state,project);
 ''')

# ---- settings ----
def _ls_settings(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(LS_META,)).fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except ValueError: saved={}
 if not isinstance(saved,dict): saved={}
 out={k:(saved[k] if type(saved.get(k)) is type(d) else d) for k,d in LS_DEFAULTS.items()}
 if out['auto'] not in LS_AUTO: out['auto']='off'
 lo,hi=LS_MIN_SEEN; out['min_seen']=min(hi,max(lo,out['min_seen']))
 return out
def _ls_ready(r,s): return r['source'] in LS_OWN or r['seen']>=s['min_seen']

# ---- making offers (inside the board's own transaction: never raises) ----
def _words(text): return {w for w in _WORD.findall((text or '').lower()) if w not in board_skills._STOP}
def _similar(a,b):
 if not a or not b: return 0.0
 return len(a&b)/len(a|b)
def _same(text): return ' '.join((text or '').casefold().split()).strip(' .!')
def _fix_text(notes):
 """The fix itself: the review's own lines before 'The whole review:' (an item review adds it), bullets dropped, a few lines at most."""
 notes=(notes or '').split('\n\nThe whole review:',1)[0]
 lines=[_BULLET.sub('',x).strip() for x in notes.splitlines()]
 lines=[x for x in lines if x and not x.upper().startswith(('PASS','FIX:'))] or [x for x in lines if x]
 return ' '.join(lines[:4])
_MARKS=re.compile(r'(?<![\w/])\*\*(?=\w)|(?<=[\w.,:;!?)])\*\*(?![\w/*])|`')
def _plain(text): return _MARKS.sub('',text or '')   # 1.258.1: a name is no Markdown, and cut in the middle of `code` it kept one mark of the two; src/**/*.py stays
def _suggest(c,project,title,detail,notes,source=''):
 if source=='person': return 'Rule: '+_cut(_plain(notes).rstrip('.'),LS_NAME_MAX-6),_cut(notes,1000),('rule' if project else 'hub_memory'),''   # 1.263.0: their own words, as they stand
 fix=_cut(_fix_text(notes),700) or 'the review asked for a fix'
 name='Lesson: '+_cut(_plain(fix).rstrip('.'),LS_NAME_MAX-8)
 text=_cut(f'Reviews asked for this fix on board work ("{_cut(title,100)}"): {fix.rstrip(".")}. Check for it before you call similar work done.',LS_TEXT_MAX)
 about='\n'.join([title or '',detail or '',notes or ''])
 try: picked=board_skills.picks(c,about,board_skills.touches_ui(about),1)
 except Exception: picked=[]
 return name,text,('memory' if project else 'hub_memory'),(picked[0][0] if picked else '')
def _expire(c,now):
 c.execute("UPDATE board_lessons SET state='expired',decided=? WHERE state='offered' AND last<?",(now,now-LS_EXPIRE_DAYS*86400))
 n=c.execute("SELECT count(*) FROM board_lessons WHERE state='offered'").fetchone()[0]
 if n>LS_OPEN_MAX:
  for r in c.execute("SELECT id FROM board_lessons WHERE state='offered' ORDER BY last LIMIT ?",(n-LS_OPEN_MAX,)).fetchall():
   c.execute("UPDATE board_lessons SET state='expired',decided=? WHERE id=?",(now,r[0]))
 c.execute("DELETE FROM board_lessons WHERE state IN ('expired','declined') AND coalesce(decided,last)<?",(now-LS_DECLINED_DAYS*86400,))
def _example(task,title,notes,now): return dict(task=task,title=_cut(title or '',120),notes=_cut(notes,300),at=now)
def lesson_offer(c,task,notes,source,who='',now=None):
 """Called by the board, inside its transaction, when a review (source review), you (owner) or a failed try (failure) asks for a fix on
 `task` (a board_tasks row). Makes or joins an offer. Returns the offer's id, or '' when nothing was kept. Never raises: a lesson must not
 break the board."""
 try:
  now=now or time.time(); s=_ls_settings(c)
  if not s['on'] or source not in LS_SOURCES or not s[source]: return ''
  notes=_cut(redact(str(notes or '').strip()),LS_NOTES_MAX)
  if not notes: return ''
  t=dict(task); project=t.get('project') or ''; title=t.get('title') or ''
  if t.get('product'):
   p=c.execute('SELECT title FROM board_tasks WHERE id=?',(t['product'],)).fetchone()
   if p: title=f"{p[0]}: {title}"
  _expire(c,now)
  words=_words(_fix_text(notes)) or _words(notes)
  best=None
  for r in c.execute("SELECT * FROM board_lessons WHERE project=? AND (state IN ('offered','accepted','saving') OR (state='declined' AND decided>?)) ORDER BY last DESC LIMIT 400",
                     (project,now-LS_DECLINED_DAYS*86400)).fetchall():
   score=_similar(words,set(json.loads(r['words'] or '[]'))) if source!='person' else float(_same(notes) in (_same(r['notes']),_same(_fix_text(r['notes'])),_same(r['text'])))
   if score>=LS_SIMILAR and (best is None or score>best[0]): best=(score,r)
  if best:
   r=best[1]; ex=json.loads(r['examples'] or '[]')
   if not any(e.get('task')==t.get('id') and e.get('notes')==_cut(notes,300) for e in ex): ex=(ex+[_example(t.get('id'),title,notes,now)])[-LS_EXAMPLES:]
   if r['state'] in ('accepted','saving'):
    c.execute('UPDATE board_lessons SET again=again+1,last=?,examples=? WHERE id=?',(now,json.dumps(ex),r['id']))
   else: c.execute('UPDATE board_lessons SET seen=seen+1,last=?,examples=? WHERE id=?',(now,json.dumps(ex),r['id']))
   if source=='person' and r['state']=='offered' and r['source'] not in LS_OWN:   # 1.263.0: a person asks for what a review asked for: it is theirs now, in their words
    name,text,target,skill=_suggest(c,project,title,'',notes,source)
    c.execute('UPDATE board_lessons SET source=?,who=?,name=?,text=?,target=? WHERE id=?',(source,_cut(who,120),name,text,target,r['id']))
   _alert(c,r['id'],s)
   return r['id']
  name,text,target,skill=_suggest(c,project,title,t.get('detail'),notes,source)
  id='ls_'+secrets.token_hex(8)
  c.execute('INSERT INTO board_lessons(id,project,task,source,who,title,notes,name,text,target,skill,words,seen,again,examples,state,at,last) '
   "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1,0,?,'offered',?,?)",
   (id,project,t.get('id') or '',source,_cut(who,120),_cut(title,300),notes,name,text,target,skill,json.dumps(sorted(words)[:200]),
    json.dumps([_example(t.get('id'),title,notes,now)]),now,now))
  _alert(c,id,s)
  return id
 except Exception:
  return ''
def lessons_from_person(c,project,title,texts,who='',now=None):
 """Hub 1.263.0: a person's own words in a review of a change, inside the caller's transaction: the sentences that read like a rule are offered as rules of
 that project (at most RW_MOST for all of them). Never raises, so a review is sent whatever becomes of this. Returns the offers' ids."""
 try:
  from hubstore.review_words import RW_MOST, review_rules_of
  if not project: return []
  rules=[]
  for text in texts:
   for r in review_rules_of(text):
    if r not in rules: rules.append(r)
  return [id for r in rules[:RW_MOST] for id in [lesson_offer(c,dict(id='',project=project,title=title,detail=''),r,'person',who,now)] if id]
 except Exception: return []
def _alert(c,id,s):
 """Once per offer, when it is ready (seen min_seen times): the opt-in lessons alert. Names and counts only."""
 r=c.execute('SELECT * FROM board_lessons WHERE id=?',(id,)).fetchone()
 if not r or r['state']!='offered' or r['alerted'] or not _ls_ready(r,s): return
 c.execute('UPDATE board_lessons SET alerted=1 WHERE id=?',(id,))
 try:
  from hubstore.notify_send import notify_event
  n=c.execute("SELECT count(*) FROM board_lessons WHERE state='offered' AND "+_LS_READY,(s['min_seen'],)).fetchone()[0]
  notify_event('lessons','A lesson from a board review waits for you',f"{_pname(c,r['project'])}: {n} lesson{'s' if n!=1 else ''} to keep or drop (Board, Lessons)",open='#board/lessons/'+r['id'])
 except Exception: pass

# ---- views ----
def _pname(c,project):
 if not project: return 'No project'
 r=c.execute('SELECT name FROM projects WHERE id=?',(project,)).fetchone()
 return r[0] if r else project
def _state(r,now):
 if r['state']=='saving' and (r['decided'] or 0)<now-LS_SAVING_FOR: return 'offered'
 return r['state']
def _view(c,r,now=None):
 now=now or time.time(); d=dict(r)
 for k in ('words','alerted'): d.pop(k,None)
 d['examples']=json.loads(d['examples'] or '[]'); d['state']=_state(r,now); d['project_name']=_pname(c,r['project'])
 if d['state']=='offered': d['name']=_plain(d['name'])   # 1.258.1: also one that was offered before
 return d

def board_lessons(state: str='offered',project_id: str='',limit: int=50):
 """Admin (portal): the lessons loop. state offered (waiting for you, the default), accepted, declined, expired or all; project_id keeps one
 project's. Returns the settings, the lessons (each its suggested name, text and target, the skill that fits, how often reviews asked for
 it, up to five examples, and for a kept one how often it was asked for again since), counts by state, and the skills you may pick. once (1.263.0, with
 state offered): the ones a review asked for too few times to be offered yet."""
 if state not in ('offered','accepted','declined','expired','all'): raise ValueError('state is offered, accepted, declined, expired or all')
 if not isinstance(project_id,str) or isinstance(limit,bool) or not isinstance(limit,int): raise ValueError('Invalid arguments')
 limit=max(1,min(limit,200)); now=time.time()
 with connect() as c:
  s=_ls_settings(c)
  where,args=[],[]
  if state=='offered': where.append("(state='offered' OR (state='saving' AND decided<?))"); args.append(now-LS_SAVING_FOR)
  elif state!='all': where.append('state=?'); args.append(state)
  if project_id: where.append('project=?'); args.append(project_id)
  sql='SELECT * FROM board_lessons'+(' WHERE '+' AND '.join(where) if where else '')+' ORDER BY '+('seen DESC,last DESC' if state=='offered' else 'coalesce(decided,last) DESC')+' LIMIT ?'
  rows=[_view(c,r,now) for r in c.execute(sql,(*args,limit)).fetchall()]
  once=[x for x in rows if not _ls_ready(x,s)] if state=='offered' else []
  if state=='offered': rows=[x for x in rows if _ls_ready(x,s)]
  counts={k:0 for k in ('offered','gathering','accepted','declined','expired')}
  for r in c.execute('SELECT state,source,seen,decided FROM board_lessons').fetchall():
   st=_state(r,now)
   if st=='offered' and not _ls_ready(r,s): st='gathering'
   if st in counts: counts[st]+=1
  skills=[n for n,_ in board_skills._store(c)][:500]
 return dict(settings=dict(s,choices=dict(auto=LS_AUTO,targets=LS_CHOICES),ranges=dict(min_seen=LS_MIN_SEEN)),lessons=rows,once=once,counts=counts,skills=sorted(skills,key=str.casefold))

def board_lessons_set(on: bool | None=None,auto: str | None=None,review: bool | None=None,owner: bool | None=None,failure: bool | None=None,
 in_prompts: bool | None=None,min_seen: int | None=None,person: bool | None=None):
 """Admin (portal), fresh sign-in: the lessons loop's settings; leave out what stays. on (default true): offers are made. auto (default
 off): off (a person decides every offer), project_memories (an offer seen min_seen times becomes a memory of its project by itself) or
 memories_and_skills (also hub-wide memories and skill changes). review, owner, failure: which fixes make offers (a review's FIX, your own
 fix, a failed try's report; the last is off by default). person (1.263.0, default true): your own words in a review of a change are offered as rules. in_prompts (default true): kept lessons are named in the project's board work and
 review prompts. min_seen (1 to 5, default 2): how often agents' reviews must ask for a fix before it is offered; your own words count at once."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); s=_ls_settings(c)
  for k,v in (('on',on),('review',review),('owner',owner),('person',person),('failure',failure),('in_prompts',in_prompts)):
   if v is None: continue
   if not isinstance(v,bool): raise ValueError(f'{k} is true or false')
   s[k]=v
  if auto is not None:
   if auto not in LS_AUTO: raise ValueError('auto is one of: '+', '.join(LS_AUTO))
   s['auto']=auto
  if min_seen is not None:
   lo,hi=LS_MIN_SEEN
   if isinstance(min_seen,bool) or not isinstance(min_seen,int) or not lo<=min_seen<=hi: raise ValueError(f'min_seen is a whole number from {lo} to {hi}')
   s['min_seen']=min_seen
  c.execute('DELETE FROM meta WHERE key=?',(LS_META,)); c.execute('INSERT INTO meta(key,value) VALUES(?,?)',(LS_META,json.dumps(s,sort_keys=True)))
 return board_lessons()['settings']

# ---- deciding ----
def _clean_choice(r,name,text,target,skill):
 name=(name if isinstance(name,str) and name.strip() else _plain(r['name'])).strip()
 text=(text if isinstance(text,str) and text.strip() else r['text']).strip()
 target=target or r['target']; skill=(skill if isinstance(skill,str) and skill.strip() else r['skill']).strip()
 if len(name)>160: raise ValueError('name: up to 160 characters')
 if len(text)>LS_TEXT_MAX*4: raise ValueError(f'text: up to {LS_TEXT_MAX*4} characters')
 if target not in LS_CHOICES: raise ValueError('target is rule or memory (this project), hub_memory (every project) or skill')
 if target in ('memory','rule') and not r['project']: raise ValueError('This lesson came from work with no project: keep it as a hub-wide memory or in a skill')
 if target=='rule' and len(text)>1000: raise ValueError('A rule for agents has up to 1000 characters: shorten it, or keep it as a memory')
 if target=='skill' and not skill: raise ValueError('Pick the skill to add it to')
 return name,text,target,skill
def _add_to_skill(skill,text,title):
 from hubstore.skills import skill_get, skill_publish
 got=skill_get(skill,include_files=True); files=dict(got['contents'])
 md=lesson_line(files['SKILL.md'],text)
 if md==files['SKILL.md']: return dict(version=got['version'],unchanged=True)
 files['SKILL.md']=md
 return skill_publish(skill,files,_cut(f'Lesson from board reviews of "{title}"',300),'web')
LS_INTRO='Fixes that reviews of board work kept asking for. Check for them before you call the work done.'
def lesson_line(skill_md,text,intro=LS_INTRO):
 """SKILL.md with one more line in its lessons section, or as it was when the line is there (1.253.0: suggestions from finished sessions use it too)."""
 md=skill_md.rstrip('\n'); line='- '+' '.join(text.split())
 if line in md.splitlines(): return skill_md
 lines=md.split('\n')
 if LS_SECTION in lines:
  i=lines.index(LS_SECTION)+1
  while i<len(lines) and not lines[i].startswith('## '): i+=1
  while i>0 and not lines[i-1].strip(): i-=1
  lines.insert(i,line); md='\n'.join(lines)
 else: md+=f'\n\n{LS_SECTION}\n\n{intro}\n\n{line}'
 return md+'\n'
def _keep(r,name,text,target,skill,by):
 """Save the lesson where it goes (outside any transaction: memory_save and skill_publish open their own). Returns what it became."""
 from hubstore.memory import memory_save
 if target=='rule':   # 1.263.0
  from hubstore.decision_memory import decision_add
  got=decision_add(r['project'],text,[dict(kind='item',ref=r['task'])] if r['task'] else [dict(kind='note',ref=_cut(r['title'] or 'a review',200))],owner=r['who'] if r['source'] in LS_OWN and r['who'] not in ('','You') else '')
  return f"rule for agents in {r['project']} ({got['id']})",got
 if target=='memory':
  got=memory_save(r['project'],name,text,False,'web'); where=f'memory "{name}" in {r["project"]}'
 elif target=='hub_memory':
  got=memory_save('',name,text,True,'web'); where=f'hub-wide memory "{name}"'
 else:
  got=_add_to_skill(skill,text,r['title']); where=f'skill {skill} version {got.get("version","")}'
 if isinstance(got,dict) and got.get('waiting'): where+=' (waits for review)'
 if isinstance(got,dict) and got.get('saved') is False and not got.get('waiting'): raise ValueError('The hub did not save it: '+_cut(json.dumps(got),200))
 return where,got
def _claim(id,now):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM board_lessons WHERE id=?',(id,)).fetchone()
  if not r or _state(r,now)!='offered': return None
  c.execute("UPDATE board_lessons SET state='saving',decided=? WHERE id=?",(now,id))
  return dict(r)
def _accept(id,name='',text='',target='',skill='',by='You (portal)'):
 if not isinstance(id,str) or not id: raise ValueError('Name a lesson (its id)')
 now=time.time()
 with connect() as c:
  r=c.execute('SELECT * FROM board_lessons WHERE id=?',(id,)).fetchone()
  if not r or _state(r,now)!='offered': raise _gone()
  name,text,target,skill=_clean_choice(r,name,text,target,skill)
 r=_claim(id,now)
 if not r: raise _gone()
 try: where,got=_keep(r,name,text,target,skill,by)
 except Exception:
  with connect() as c: c.execute("UPDATE board_lessons SET state='offered',decided=NULL WHERE id=? AND state='saving'",(id,))
  raise
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute("UPDATE board_lessons SET state='accepted',name=?,text=?,target=?,skill=?,decided=?,decided_by=?,result=? WHERE id=?",
   (name,text,target,skill,time.time(),_cut(by,120),_cut(where,300),id))
  if r['task'] and c.execute('SELECT 1 FROM board_tasks WHERE id=?',(r['task'],)).fetchone():
   from hubstore.board import _event
   _event(c,r['task'],f'Lesson kept by {by}: saved as {where}')
  out=_view(c,c.execute('SELECT * FROM board_lessons WHERE id=?',(id,)).fetchone())
 return dict(out,secrets=got.get('secrets') if isinstance(got,dict) else None)
def board_lesson_accept(id: str,name: str='',text: str='',target: str='',skill: str=''):
 """Admin (portal): keep a lesson. Leave out what stays as suggested; name and text are yours to edit; target memory (its project's
 memories), hub_memory (every project's), rule (1.263.0: a rule for agents in its project) or skill (a "Lessons from reviews" section added to that skill as a new version). It is saved as the
 portal, so the hub's secret checks and the skill store's rules apply."""
 return _accept(id,name,text,target,skill)
def board_lesson_decline(id: str,undo: bool=False):
 """Admin (portal): drop a lesson. Fixes like it that come later join it and stay dropped (for 90 days). undo (hub 1.214.0, the portal's
 Undo; hubstore/undo.py): answer with `undo`, the value undo_restore takes within an hour to put the lesson back among the offers."""
 if not isinstance(undo,bool): raise ValueError('undo must be true or false')
 return _decline(id,'You (portal)',undo)
def _decline(id,by,undo=False,token=''):
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM board_lessons WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
  if not r or _state(r,now)!='offered': raise _gone()
  token=undo_keep(c,'lesson',r['name'],dict(id=id,state=r['state'],decided=r['decided'],decided_by=r['decided_by'],dropped=now),project=r['project'],who='web',token=token) if undo else ''
  c.execute("UPDATE board_lessons SET state='declined',decided=?,decided_by=? WHERE id=?",(now,_cut(by,120),id))
  out=_view(c,c.execute('SELECT * FROM board_lessons WHERE id=?',(id,)).fetchone(),now)
  return dict(out,undo=token) if token else out
def _undrop(c,p,ctx,row):
 """Undo of a drop (hubstore/undo.py): the offer waits again as it did, keeping what joined it meanwhile (how often it was seen, examples)."""
 r=c.execute('SELECT state,decided FROM board_lessons WHERE id=?',(p.get('id'),)).fetchone()
 if not r: raise ValueError('the lesson is gone')
 if r['state']!='declined' or r['decided']!=p.get('dropped'): raise ValueError('the lesson was decided again since')
 c.execute('UPDATE board_lessons SET state=?,decided=?,decided_by=? WHERE id=?',(p.get('state') or 'offered',p.get('decided'),p.get('decided_by') or '',p['id']))
undo_kind('lesson',_undrop,owner=True,noun=('lesson','lessons'))

def lessons_settle():
 """The board's tick, outside its transaction: with auto on, keep the offers it covers by themselves. Returns how many were kept."""
 with connect() as c:
  s=_ls_settings(c)
  if s['auto']=='off' or not s['on']: return 0
  targets=('memory',) if s['auto']=='project_memories' else LS_TARGETS
  ids=[r[0] for r in c.execute(f"SELECT id FROM board_lessons WHERE state='offered' AND seen>=? AND target IN ({','.join('?'*len(targets))}) ORDER BY last LIMIT 20",
   (s['min_seen'],*targets)).fetchall()]
 n=0
 for id in ids:
  try: _accept(id,by='The hub (lessons kept by themselves)'); n+=1
  except Exception: pass
 return n

# ---- closing the loop: kept lessons in the board's prompts ----
def lesson_lines(c,project,review=False):
 """Lines for a board prompt naming the lessons a person kept for this project (and hub-wide ones), from the memory's current text; []
 when there are none or in_prompts is off."""
 try:
  if not _ls_settings(c)['in_prompts']: return []
  rows=c.execute("SELECT * FROM board_lessons WHERE state='accepted' AND target IN ('memory','hub_memory') AND (project=? OR target='hub_memory') ORDER BY decided DESC LIMIT 40",
   (project or '',)).fetchall()
  out,seen,room=[],set(),LS_PROMPT_CHARS
  for r in rows:
   key=(r['target'],r['project'] if r['target']=='memory' else '',r['name'])
   if key in seen: continue
   seen.add(key)
   m=(c.execute('SELECT body FROM memories WHERE project=? AND name=?',(r['project'],r['name'])) if r['target']=='memory' else
      c.execute('SELECT body FROM hub_memories WHERE name=?',(r['name'],))).fetchone()
   if not m: continue   # the memory was deleted: the lesson no longer counts
   line='- '+_cut(' '.join(m[0].split()),400)
   if len(line)>room: break
   out.append(line); room-=len(line)
   if len(out)>=LS_PROMPT_MAX: break
  if not out: return []
  head=('Lessons a person kept from earlier reviews of work here. Check that this work does not repeat them, and say FIX when it does:' if review else
   'Lessons a person kept from earlier reviews of work here (memories of this hub). Avoid repeating these mistakes:')
  return [head,*out,'']
 except Exception:
  return []

# ---- the approvals inbox (kind lesson) ----
def _approval(c,r):
 where={'memory':'a memory of '+_pname(c,r['project']),'hub_memory':'a hub-wide memory','rule':'a rule for agents in '+_pname(c,r['project']),'skill':'the skill '+(r['skill'] or '?')}[r['target'] if r['target'] in LS_CHOICES else 'memory']
 return dict(id='lesson:'+r['id'],kind='lesson',project=r['project'],project_name=_pname(c,r['project']),what=_cut(f"keep {'what you asked for in a review' if r['source']=='person' else 'a lesson from board reviews'} as {where}",300),
  asked_by=_cut(f"{r['who'] or 'a review'} on “{r['title']}”",160),at=r['last'],lesson=r['id'],name=_plain(r['name']),text=r['text'],target=r['target'],skill=r['skill'],
  seen=r['seen'],decide=['approve','decline'])
def _items():
 from hubstore.session_lessons import sug_items   # 1.253.0: suggestions from finished sessions, beside the lessons
 now=time.time()
 with connect() as c:
  s=_ls_settings(c); more=sug_items(c)
  if not s['on']: return more
  return more+[_approval(c,r) for r in c.execute("SELECT * FROM board_lessons WHERE state='offered' AND "+_LS_READY+" ORDER BY last LIMIT ?",(s['min_seen'],LS_OPEN_MAX)).fetchall()
          if _state(r,now)=='offered']
def _decide(ref,decision,by,actor,token=''):
 if isinstance(ref,str) and ref.startswith('sg_'):
  from hubstore.session_lessons import sug_decide
  return sug_decide(ref,decision,token)
 with connect() as c:
  r=c.execute('SELECT * FROM board_lessons WHERE id=?',(ref,)).fetchone()
  if not r or _state(r,time.time())!='offered': raise _gone()
  item=_approval(c,r)
 if decision=='approved': got=_accept(ref,by=by); done=dict(state='accepted',result=got['result'])
 else: _decline(ref,by,bool(token),token); done=dict(state='declined')
 return dict(item,done=done)
approvals_source('lesson',_items); approvals_decider('lesson',_decide)
