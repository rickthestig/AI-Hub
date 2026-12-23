"""Ask the hub a real question (hub 1.252.0; docs/ask-the-hub.md, hubweb/answer_ops.py, static/js/hub-answers.js): the hub finds what it holds about it, and a
model may then write an answer from exactly that.

First the sources, with no model: memories, saves, board tasks, the asker's own quick tasks, skills and files that share words with the question (any of
them, rare ones first; hubstore/search_all.py wants every word) or are about the same thing (search by meaning, when it is on). At most three of a kind,
twelve in all, each with its date. Then, only when a person presses Write an answer and says who writes, a text run (hubstore/text_runs.py) with those
sources quoted. Its sentences carry the numbers of the sources they come from; a number that is not among them is taken out.

What a person can find is what they can read: text_scope says which projects, their own quick tasks alone, never another person's conversation. A file that
is kept back (.aihubignore), looks like it holds a secret or has a credential's name is no source, nor is any other text with a secret in it. The routing
rules of each source's project are asked per writer: what may not go to a cloud is left out of what a cloud writer gets, and the page says how many that is.

Kept in hub_answers, a row per question: the question, up to 300 characters of each source, the answer. Rows of one thread are a question and its follow-ups.
Everybody has their own; nobody else, the owner included, can open them. They go with the retention times (prompts: question and sources; replies: the
answer), with the person, and with the project they were asked in (hubstore/answers_store.py). An answer is data: nothing here saves, approves or starts anything with it."""
import hashlib, json, math, re, secrets, time
from hubstore.briefing import STOP, _stem
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.answers_store import FIXED_LESS
from hubstore.holds import HELD_PROJECTS, HELD_USERS, RT_GONE
from hubstore.lookups import _multi_user
from hubstore.text_runs import TEXT_DONE, TEXT_PROMPT, text_clean, text_run_result, text_run_start, text_run_stop, text_look, text_run_writers, text_scope, text_whose

ASK_MAX=4000; ASK_KIND=3; ASK_ALL=12; ASK_SHOWN=300; ASK_SENT=900; ASK_TERMS=24; ASK_SCAN=2000; ASK_THREADS=200; ASK_TURNS=20; ASK_OPEN=20000; ASK_FILE_TERMS=6
ASK_KINDS=dict(memory='Memory',save='Save',task='Board task',quick='Quick task',skill='Skill',file='File')
_MORE_STOP=set('did does say said says tell show give get got please know knew find where much many more most any some all about again still ever never just also would should only really actually '
 'happen happened again am been being because before after during between each few other such no nor off out over under up down very go goes going gone went'.split())
_CJK=re.compile('['+chr(0x3040)+'-'+chr(0x30ff)+chr(0x3400)+'-'+chr(0x4dbf)+chr(0x4e00)+'-'+chr(0x9fff)+chr(0xac00)+'-'+chr(0xd7af)+']')
_NEWS=set('left todo next change changed changes lately recently recent latest newest status state progress new news open remaining finished done update updates'.split())
_KIND_LOOK=dict(memory='memory',skill='skill',quick='handoff')

# ---- words ----
def ask_terms(text):
 """The words of a question that are worth looking for, in their first order: [(as written, as compared)]. Any script: a run of Chinese or Japanese is cut
 into pairs of characters, since nothing separates its words."""
 out=[]; seen=set()
 for w in re.findall(r'\w+',str(text or '').casefold()):
  if _CJK.search(w): got=[(w[i:i+2],w[i:i+2]) for i in range(max(1,len(w)-1))]
  elif w in STOP or w in _MORE_STOP or (len(w)<2 and not w.isdigit()): continue
  else: got=[(w,_stem(w) if w.isascii() else w)]
  for a,b in got:
   if b not in seen: seen.add(b); out.append((a,b))
 return out
def _finder(term): return re.compile(re.escape(term) if _CJK.search(term) else r'(?<![^\W_])'+re.escape(term))
def _around(text,terms,width):
 """About `width` characters of the text on as many of the words as fit, from a word's start to a word's end."""
 text=str(text or '').strip()
 if len(text)<=width: return text
 low=text.casefold(); low=low if len(low)==len(text) else text.lower()
 if len(low)!=len(text): low=text   # a script whose small letters are longer: then as written
 at=sorted((m.start(),t) for t in terms for m in list(_finder(t).finditer(low))[:40])
 best=0; most=0
 for i,(p,_) in enumerate(at):
  got=len({t for q,t in at[i:i+60] if q<p+width*0.8})
  if got>most: most,best=got,p
 start=max(0,min(best-width//6,len(text)-width)); end=start+width
 if start:
  cut=re.search(r'\s',text[start:start+60]); start+=cut.end() if cut else 0
 piece=text[start:end]
 if end<len(text):
  cut=re.search(r'\s\S{0,60}$',piece); piece=piece[:cut.start()] if cut and cut.start()>width//2 else piece
 return ('… ' if start else '')+piece.strip()+(' …' if end<len(text) else '')
def _digest(text): return hashlib.sha256(' '.join(str(text or '').split()).casefold().encode('utf-8','replace')).hexdigest()[:16]

# ---- what there is ----
def _in(scope): return ('',()) if scope is None else (f" IN ({','.join('?'*len(scope))})",tuple(sorted(scope)))
def _of(c,sql,col,scope,order='',args=()):
 """Rows of `sql` whose project (`col`) is in the scope (None: every one); a scope of any size."""
 if scope is None: return c.execute(sql+order,args).fetchall()
 out=[]; ids=sorted(scope)
 for i in range(0,len(ids),400): out+=c.execute(sql+(' AND ' if ' WHERE ' in sql else ' WHERE ')+f"{col} IN ({','.join('?'*len(ids[i:i+400]))})"+order,(*args,*ids[i:i+400])).fetchall()
 return out
def _own_quick(c,owner,sender):
 """SQL for the asker's own quick tasks: no board work, no text run, no conversation of somebody else."""
 mine="(x.talk IS NOT NULL AND t.owner=?)"; args=[owner]
 if sender in ('','web'):
  mine+=" OR (x.talk IS NULL"+(" AND h.from_device='web'" if _multi_user(c) else '')+')'
 else: mine+=' OR (x.talk IS NULL AND h.from_device IN (SELECT token FROM token_users WHERE user=?))'; args.append(owner or '-')
 return (" FROM prompt_handoffs h LEFT JOIN talk_turns x ON x.handoff=h.id LEFT JOIN talks t ON t.id=x.talk WHERE h.status='answered' AND h.background=0 AND h.project='' "
  "AND h.id NOT IN (SELECT handoff FROM text_runs) AND h.id NOT IN (SELECT handoff FROM board_tasks WHERE handoff<>'') AND ("+mine+')'),args
def _quick_doc(r,whose):
 """whose: text_whose. One whose words are from a project is that project's; when nobody knows which any more, it is no source."""
 project=whose.get(r['id'])
 if project is None: return None
 said=(r['prompt'] or '')[r['lead'] or 0:]; reply=r['reply'] or ''
 if RT_GONE in (said,reply) or not reply.strip(): return None
 return dict(kind='quick',ref=r['id'],project=project,revision=0,title=_cut(' '.join(said.split()),80),body=said+'\n\nThe answer:\n'+reply,at=r['finished'] or r['created'])
def _save_doc(r):
 try: m=json.loads(r['metadata'])
 except ValueError: return None
 if m.get('device')=='AI Hub': return None   # the hub's own housekeeping
 body=str(m.get('summary') or '')+('\n\nNext: '+str(m['next_steps']) if m.get('next_steps') else '')
 return dict(kind='save',ref=str(r['revision']),project=r['project'],revision=r['revision'],title=f"Revision {r['revision']}",body=body,at=r['created']) if body.strip() else None
def _task_doc(r):
 said=[r['detail'],('The last answer:\n'+r['result']) if r['result'] else '',('The review:\n'+r['review']) if r['review'] else '',('Note: '+r['note']) if r['note'] else '']
 return dict(kind='task',ref=r['id'],project=r['project'],revision=0,title=r['title'],body='\n\n'.join(x for x in said if x),at=r['updated'])
def _memory_doc(r,project): return dict(kind='memory',ref=r['name'],project=project,revision=0,title=r['name'],body=r['body'],at=r['updated'] or 0)
def _skill_doc(r): return dict(kind='skill',ref=r['name'],project='',revision=r['latest'],title=r['name'],body=r['description'],at=r['updated'])
def _docs(c,owner,sender,scope,project):
 """Everything but files that this person may read, in one project when one is chosen."""
 where={project} if project else scope; out=[]
 out+=[_memory_doc(r,'') for r in c.execute('SELECT name,body,updated FROM hub_memories')]   # hub-wide ones hold for every project
 out+=[_memory_doc(r,r['project']) for r in _of(c,'SELECT project,name,body,updated FROM memories','project',where)]
 saves=_of(c,'SELECT project,revision,created,metadata FROM checkpoints','project',where,f' ORDER BY created DESC LIMIT {ASK_SCAN}')
 out+=[d for r in sorted(saves,key=lambda r:-r['created'])[:ASK_SCAN] for d in [_save_doc(r)] if d]
 tasks=_of(c,'SELECT id,title,detail,result,review,note,project,updated FROM board_tasks','project',where,f' ORDER BY updated DESC LIMIT {ASK_SCAN}')
 out+=[_task_doc(r) for r in sorted(tasks,key=lambda r:-r['updated'])[:ASK_SCAN]]
 if not project:
  sql,args=_own_quick(c,owner,sender); quick=c.execute('SELECT h.*,x.lead,x.talk'+sql+f' ORDER BY h.created DESC LIMIT {ASK_SCAN}',args).fetchall(); whose=text_whose(c,[r['id'] for r in quick]); there={r[0] for r in c.execute('SELECT id FROM projects')} if scope is None else scope
  out+=[d for r in quick for d in [_quick_doc(r,whose)] if d and (not d['project'] or d['project'] in there)]
  out+=[_skill_doc(r) for r in c.execute('SELECT name,description,latest,updated FROM skills')]
 return out
def _file_text(c,project,path,revision=0):
 """(text or None, the revision it is of, its manifest) of a file of the project now, or at a revision that is still kept."""
 from hubstore.project_state import _text
 r=c.execute('SELECT revision FROM projects WHERE id=?',(project,)).fetchone(); rev=revision or (r['revision'] if r else 0)
 m=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project,rev)).fetchone(); m=json.loads(m['manifest']) if m else {}
 return _text(c,m[path]) if path in m else None,rev,m
def _file_doc(c,project,path,revision=0):
 """A file as a source, or None when it is gone or kept back: .aihubignore, a credential's name, something that looks like a secret in it."""
 from hubstore.recipes import _ignored, _why_left_out
 text,rev,m=_file_text(c,project,path,revision)
 if text is None or _why_left_out(c,path,text,_ignored(c,m),[]): return None
 r=c.execute('SELECT revision,created FROM file_versions WHERE project=? AND path=? AND revision<=? ORDER BY revision DESC LIMIT 1',(project,path,rev)).fetchone()
 return dict(kind='file',ref=path,project=project,revision=rev,title=path,body=text,at=r['created'] if r else 0)
def _holds_secret(text):
 from hubstore.secret_checks import find
 try: return bool(find(text))
 except Exception: return True
def _live(c,owner,sender,scope,s):
 """One source as it is now: (the document or None, 'hidden' when this person may not read it any more, 'gone' when it is not there)."""
 p=s['project']
 if p and ((scope is not None and p not in scope) or not c.execute('SELECT 1 FROM projects WHERE id=?',(p,)).fetchone()): return None,'hidden' if scope is not None and p not in scope else 'gone'
 k,ref=s['kind'],s['ref']; d=None
 if k=='memory':
  r=(c.execute('SELECT name,body,updated FROM memories WHERE project=? AND name=?',(p,ref)) if p else c.execute('SELECT name,body,updated FROM hub_memories WHERE name=?',(ref,))).fetchone(); d=_memory_doc(r,p) if r else None
 elif k=='save':
  r=c.execute('SELECT project,revision,created,metadata FROM checkpoints WHERE project=? AND revision=?',(p,int(ref))).fetchone(); d=_save_doc(r) if r else None
 elif k=='task':
  r=c.execute('SELECT id,title,detail,result,review,note,project,updated FROM board_tasks WHERE id=?',(ref,)).fetchone()
  if r and r['project']!=p: r=None   # moved to another project
  if r and not p and scope is not None: return None,'hidden'
  d=_task_doc(r) if r else None
 elif k=='quick':
  sql,args=_own_quick(c,owner,sender); r=c.execute('SELECT h.*,x.lead,x.talk'+sql+' AND h.id=?',(*args,ref)).fetchone(); d=_quick_doc(r,text_whose(c,[r['id']])) if r else None
  if d and d['project']!=p: d=None
 elif k=='skill':
  r=c.execute('SELECT name,description,latest,updated FROM skills WHERE name=?',(ref,)).fetchone(); d=_skill_doc(r) if r else None
 elif k=='file':
  d=_file_doc(c,p,ref)
  if d and s.get('part') is not None:   # found by meaning: the part of it that is about the question
   from hubstore.meaning import _mn_parts
   parts=_mn_parts(d['body']); d=dict(d,part=s['part'],about=parts[s['part']]) if s['part']<len(parts) else d
 return d,'' if d else 'gone'

# ---- finding ----
class _Terms:
 """The words a question is looked up by: the 24 rarest of those that are there, as written (words) and as compared (terms), with what each counts (idf)."""
 def __init__(self,pairs,weights,has,n):
  df=[sum(h) for h in has]; idf=[math.log(1+(n-d+0.5)/(d+0.5))*w for d,w in zip(df,weights)]
  best=sorted(sorted(range(len(pairs)),key=lambda j:(not df[j],-idf[j]))[:ASK_TERMS]); self.keep=best
  self.words=[pairs[j][0] for j in best]; self.terms=[pairs[j][1] for j in best]; self.idf=[idf[j] for j in best]; self.find=[_finder(t) for t in self.terms]; self.total=sum(self.idf) or 1
  top=max(self.idf,default=0); self.common={t for j,t in zip(best,self.terms) if df[j]>max(12,n*0.05) and idf[j]<0.6*top}
def _weigh(docs,pairs,weights):
 """(documents with a score, the words): by the words a document has (rare ones count more, in a title too) as a part of all the question asks for. Fast: a plain
 look for each word first, then a careful one, at a word's start, for the best of each kind."""
 n=len(docs); lows=[(d['title'].casefold(),d['body'].casefold()) for d in docs]
 has=[[t in a or t in b for a,b in lows] for _,t in pairs]; T=_Terms(pairs,weights,has,n); has=[has[j] for j in T.keep]; terms,idf=T.terms,T.idf; rough=[]
 for i in range(n):
  s=sum(idf[j]*(1.5 if terms[j] in lows[i][0] else 1) for j in range(len(terms)) if has[j][i])
  if s: rough.append((s,i))
 out=[]; seen={}
 for s,i in sorted(rough,key=lambda x:(-x[0],-docs[x[1]]['at'])):
  k=docs[i]['kind']; seen[k]=seen.get(k,0)+1
  if seen[k]>60: continue
  got=_one(docs[i],lows[i],T)
  if got: out.append(got)
 return out,T
def _one(d,low,T):
 score=0; hits=[]
 for j,f in enumerate(T.find):
  a=bool(f.search(low[0])); b=sum(1 for _ in zip(range(8),f.finditer(low[1])))
  if a or b: hits.append(T.terms[j]); score+=T.idf[j]*((0.6+0.4*b/(b+1.5) if b else 0.6)+(0.5 if a else 0))
 if not hits or (len(hits)<2 and hits[0] in T.common): return None   # one common word is no match
 return dict(d,score=score/T.total,hits=hits)
def _find_files(c,sender,scope,project,T):
 """Files by the full-text index: the two or three rarest words together, then each alone. Whole files are read for the best few only."""
 from hubstore.search import search_files
 if scope is not None and not scope: return []
 words,terms,idf=T.words,T.terms,T.idf; top=max(idf,default=0); auth='' if sender in ('','web') else sender; order=sorted(range(len(terms)),key=lambda j:-idf[j])[:ASK_FILE_TERMS]; found={}; counts={}
 def ask(js,weight):
  rows=search_files(' '.join(words[j] for j in js),project,25,auth)
  if not rows and any(words[j]!=terms[j] for j in js): rows=search_files(' '.join(terms[j] for j in js),project,25,auth)
  for i,r in enumerate(rows):
   if scope is None or r['project'] in scope: found[(r['project'],r['path'])]=max(found.get((r['project'],r['path']),0),weight+len(js)+1/(2+i))
  return len(rows)
 for j in order: counts[j]=ask([j],idf[j]/(top or 1))
 rare=[j for j in sorted(counts,key=lambda j:(counts[j],-idf[j])) if counts[j]][:3]
 if len(rare)>1: ask(rare,3)
 if len(rare)>2: ask(rare[:2],2)
 out=[]
 for (p,path),_ in sorted(found.items(),key=lambda x:-x[1])[:12]:
  d=_file_doc(c,p,path)
  got=d and _one(d,(d['title'].casefold(),d['body'].casefold()),T)
  if got: out.append(got)
 return out
def _find_meaning(c,owner,sender,scope,project,question,have):
 """What search by meaning finds, in the same scope. It only adds: off, it changes nothing."""
 from hubstore.meaning import meaning_hits
 where={project} if project else scope; near={'memory':None if where is None else ['*',*sorted(where)],'file':None if where is None else sorted(where),'skill':None}; out=[]
 for kind in ('memory','file','skill'):
  if (kind=='skill' and project) or (kind=='file' and near[kind]==[]): continue
  for s,key,part,sim in meaning_hits(kind,question,near[kind],8):
   p='' if s in ('*','') else s; at=(kind,p,key)
   if at in have: have[at]['score']+=sim*0.5; continue
   d,_=_live(c,owner,sender,scope,dict(kind=kind,ref=key,project=p,part=part if kind=='file' else None))
   if d: out.append(dict(d,score=sim*0.6,hits=[]))
 return out
def _named(c,scope,question):
 """The projects a question names in full, among those this person may read."""
 low=' '.join(question.split()).casefold(); out=set()
 for r in _of(c,'SELECT id,name FROM projects','id',scope):
  name=' '.join((r['name'] or '').split()).casefold()
  if len(name)>1 and name in low and (_CJK.search(name) or re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',low)): out.add(r['id'])
 return out
def _newest(docs,projects,have):
 """The newest two saves and board tasks of each project: what a question about the project itself ("What is left to do in Shop?") is about, whatever its words."""
 out=[]; n={}
 for d in sorted((d for d in docs if d['project'] in projects and d['kind'] in ('save','task') and (d['kind'],d['project'],d['ref']) not in have),key=lambda d:-d['at']):
  k=(d['project'],d['kind']); n[k]=n.get(k,0)+1
  if n[k]<3: out.append(dict(d,score=0.12,hits=[]))
 return out
def _find(owner,sender,question,project,before=''):
 """The sources for a question, best first and numbered: at most three of a kind and twelve in all. before: the questions this one follows up on."""
 from hubstore.meaning import meaning_catch_up
 now=time.time(); mine=ask_terms(question); old=[t for t in ask_terms(before) if t[1] not in {x[1] for x in mine}]
 pairs=(mine[:4*ASK_TERMS]+old[:ASK_TERMS]); weights=[1.0 if i<len(mine[:4*ASK_TERMS]) else 0.5 for i in range(len(pairs))]
 with connect() as c: scope=text_scope(c,owner,sender)
 meaning_catch_up('memory',None if scope is None and not project else ['*',*([project] if project else sorted(scope))])
 with connect() as c:
  got=[]; docs=_docs(c,owner,sender,scope,project); named=_named(c,{project} if project else scope,question)
  if pairs: got,T=_weigh(docs,pairs,weights); got+=_find_files(c,sender,scope,project,T)
  for d in got: d['score']+=0.35*(d['project'] in named)
  have={(d['kind'],d['project'],d['ref']):d for d in got}; got+=_find_meaning(c,owner,sender,scope,project,question,have)
  about=named or ({project} if project and all(w in _NEWS for w,_ in mine) else set()); got+=_newest(docs,about,{(d['kind'],d['project'],d['ref']) for d in got}) if len(about)<4 else []
  for d in got: d['score']+=0.05*0.5**(max(0,now-(d['at'] or 0))/86400/90)
  out=[]; kinds={}; said=set(); looks=set()
  for d in sorted(got,key=lambda d:(-round(d['score'],3),-(d['at'] or 0))):
   if len(out)>=ASK_ALL: break
   if kinds.get(d['kind'],0)>=ASK_KIND: continue
   same=_digest(d['body'])
   if same in said: continue
   text=_around(d.get('about') or d['body'] or d['title'],d['hits'],ASK_SENT)
   if _holds_secret(d['title']+'\n'+text): continue
   kept=_kept(d,len(out)+1,d['hits'],text); look=(d['project'],_digest(kept['text'])) if d['kind']=='save' else ''   # 1.258.1: saves of a project with one and the same excerpt are one source, the best of them
   if look in looks: continue
   if look: looks.add(look)
   said.add(same); kinds[d['kind']]=kinds.get(d['kind'],0)+1; out.append(kept)
 return out
def _kept(d,n,hits,text=''):
 """What is kept of a source."""
 return dict(n=n,kind=d['kind'],ref=d['ref'],project=d['project'],revision=d['revision'],title=_cut(' '.join(text_clean(d['title']).split()),160),at=d['at'],digest=_digest(d['body']),hits=hits,part=d.get('part'),
  text=text_clean(_around(text or d.get('about') or d['body'],hits,ASK_SHOWN)))

# ---- what the hub knows without a model ----
_FIXED=(r'^what (?:has )?(?:failed|broke)\b(?: (?:today|yesterday|lately|now|in the last day))?$',r'^(?:what|which tasks?|which work) (?:needs|need) (?:me|my attention|attention|you)(?: today| now)?$',
 r'^(?:what|which tasks?|who) (?:is|are) (?:running|underway|in progress|waiting|stuck)(?: now| today| right now)?$',r'^why is (?:it|everything|the board) waiting$',r'^who (?:changed|edited|touched) \S+\.\w{1,8} in .{1,80}$',r'^is .{1,80} healthy$',
 r'^(?:what happened (?:to|with)|show(?: me)?(?: the)?(?: history of)?(?: task)?) bt_[0-9a-f]{6,40}$')
def _fixed(sender,question):
 """The Hub assistant's answer when it knows this very question ("what failed today") and has something to show for it; its patterns alone are too broad."""
 q=' '.join(question.split()).rstrip('?!. ')
 if not any(re.match(p,q,re.I) for p in _FIXED): return None
 from hubstore.hub_assistant import hub_assistant_ask
 try: got=hub_assistant_ask(sender or 'web',q)
 except Exception: return None
 if not got.get('evidence') or got.get('proposed'): return None
 with connect() as c: rows=[dict(e,project=_evidence_of(c,e)) for e in got['evidence']]   # its words are of these projects: asked again whenever it is shown
 return dict(answer=_cut(got['answer'],1200),evidence=rows[:8],projects=sorted({e['project'] for e in rows if e['project']}))
def _evidence_of(c,e):
 if e['kind']=='task':
  r=c.execute('SELECT project FROM board_tasks WHERE id=?',(e['ref'],)).fetchone(); return r[0] if r else ''
 return e['ref'].rpartition('@')[0] if e['kind']=='revision' else e['ref'] if e['kind']=='project' else ''
def _fixed_now(m,scope,names):
 """That answer for who looks now: without what is about a project that is gone or that they may not read any more. Its sentence names them all, so it goes with the first."""
 f=m.get('fixed')
 if not f: return None
 may=lambda p: not p or (p in names and (scope is None or p in scope))
 out=dict(answer=f['answer'] if all(may(p) for p in f.get('projects',[])) else FIXED_LESS,evidence=[{k:e[k] for k in ('kind','ref','label')} for e in f['evidence'] if may(e.get('project'))])
 return out if out['evidence'] or out['answer']!=FIXED_LESS else None

# ---- asking ----
def _row(c,owner,id):
 r=c.execute('SELECT * FROM hub_answers WHERE id=? AND owner=?',(id,owner)).fetchone() if isinstance(id,str) and id else None
 if not r: raise ValueError('No such question of yours')
 return dict(r,sources=json.loads(r['sources']),marks=json.loads(r['marks']))
def _thread(c,owner,thread):
 return [dict(r,sources=json.loads(r['sources']),marks=json.loads(r['marks'])) for r in c.execute('SELECT * FROM hub_answers WHERE thread=? AND owner=? ORDER BY created,id',(thread,owner))]
def _open(c,row): return bool(row['handoff']) and bool(c.execute("SELECT 1 FROM prompt_handoffs WHERE id=? AND status IN ('pending','claimed')",(row['handoff'],)).fetchone())
def _put(c,r): c.execute('INSERT INTO hub_answers(id,owner,thread,question,project,sources,handoff,text,marks,created) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],r['owner'],r['thread'],r['question'],r['project'],json.dumps(r['sources'],ensure_ascii=False),r['handoff'],r['text'],json.dumps(r['marks'],ensure_ascii=False),r['created']))
def _new(): return 'aq_'+secrets.token_hex(8)
def ask_sources(owner,sender,question,project='',after='',again=''):
 """Ask: find the sources and keep the question with them. after: a question of yours that this follows up on (its words count too). again: one of yours to look
 up afresh, in its place. No model reads anything. Returns the thread, as ask_get."""
 question=text_clean(question.replace('\r\n','\n')).strip() if isinstance(question,str) else ''
 if again:
  with connect() as c: was=_row(c,owner,again); busy=_open(c,was)
  if busy: raise ValueError('An answer is being written: wait for it, or stop it first')
  question=question or was['question']; project=was['project']; after=''
 if not question: raise ValueError('Write a question first')
 if len(question)>ASK_MAX: raise ValueError(f'A question is at most {ASK_MAX} characters')
 if not isinstance(project,str): raise ValueError('project is the id of a project')
 with connect() as c:
  scope=text_scope(c,owner,sender); rows=_thread(c,owner,was['thread'] if again else _row(c,owner,after)['thread']) if again or after else []
  if after:
   project=project or rows[-1]['project']
   if len(rows)>=ASK_TURNS: raise ValueError('That is a long way from the first question: ask this one anew')
  if project and ((scope is not None and project not in scope) or not c.execute('SELECT 1 FROM projects WHERE id=?',(project,)).fetchone()): raise ValueError('No such project of yours')
 earlier=[r for r in rows if not again or r['created']<was['created']][-2:]
 found=_find(owner,sender,question,project,'\n'.join(r['question'] for r in earlier)); fixed=_fixed(sender,question); now=time.time(); id=_new()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); row=dict(id=id,owner=owner,thread=(was if again else rows[-1])['thread'] if rows else id,question=question,project=project,sources=found,handoff='',text='',marks=dict(fixed=fixed) if fixed else {},created=now)
  if again:   # a row of its own, so what is still on its way for the old one finds nothing
   if c.execute('DELETE FROM hub_answers WHERE id=? AND owner=?',(again,owner)).rowcount!=1: raise ValueError('No such question of yours')
   row['created']=was['created']
  _put(c,row)
  old=[r[0] for r in c.execute(f'SELECT thread FROM hub_answers WHERE owner=? AND owner NOT IN {HELD_USERS} AND project NOT IN {HELD_PROJECTS} GROUP BY thread ORDER BY max(created) DESC',(owner,)).fetchall()][ASK_THREADS:]
  for t in old: c.execute('DELETE FROM hub_answers WHERE thread=? AND owner=?',(t,owner))
 return ask_get(owner,sender,id)

# ---- the answer ----
RULES=('Write a short answer to the question at the end.','',
 'Answer only from the numbered sources below. After each sentence put the numbers of the sources it comes from, like [1] or [2][5]. Say so when sources disagree, and name the newer one: each has its date. '
 "If the sources do not say, write: The sources don't say. Short paragraphs or a short list, in plain text: no headings, no links. Answer in the language of the question.",'')
def _what(c,s):
 from hubstore.planted_marks import planted_name
 r=c.execute('SELECT name FROM projects WHERE id=?',(s['project'],)).fetchone() if s['project'] else None
 return f"Source [{s['n']}]: {ASK_KINDS[s['kind']].lower()} {planted_name(s['title'])}"+(f", project {planted_name(r['name'])}" if r else '')+(time.strftime(', %Y-%m-%d',time.gmtime(s['at'])) if s['at'] else '')
def _prompt(c,question,sources,earlier):
 """The text a writer gets. sources: [(kept source, its document)]; earlier: turns it may read. Cut to what a text run takes, all sources alike."""
 from hubstore.git_work import _quote
 from hubstore.planted_marks import planted_caution
 room=ASK_SENT
 while True:
  out=[*RULES,'Today is '+time.strftime('%Y-%m-%d',time.gmtime())+'.','']
  for s,d in sources:
   text=_around(d.get('about') or d['body'] or d['title'],s['hits'],room); said=planted_caution(c,[('',d['title']+'\n'+text)],_KIND_LOOK.get(s['kind'],'notes'))
   out+=(['The hub noticed about source ['+str(s['n'])+']: '+said] if said else [])+[_quote(_what(c,s),text),'']
  for r in earlier: out+=[_quote('Asked before',_cut(r['question'],600)+('\n\nThe answer then (its numbers are not those above):\n'+_cut(r['text'],1200) if r['text'] else '')),'']
  text='\n'.join([*out,'# The question','',question])
  if len(text)<=TEXT_PROMPT or room<120: return text[:TEXT_PROMPT]
  room=int(room*0.8)
def ask_write(owner,sender,id,writer):
 """Have this writer ({computer, agent, model}) write an answer to your last question from the sources it shows. What the rules of a source's project keep from
 the writer is left out, and so is one that is gone or that you may not read any more. Returns the thread."""
 with connect() as c:
  row=_row(c,owner,id); rows=_thread(c,owner,row['thread']); scope=text_scope(c,owner,sender)
  if rows[-1]['id']!=row['id']: raise ValueError('Only the last question of a conversation can be answered. Ask it anew')
  if _open(c,row): raise ValueError('An answer is being written already')
  live=[(s,d) for s in row['sources'] for d,_ in [_live(c,owner,sender,scope,s)] if d]
  live=[(dict(_kept(d,s['n'],s['hits']),text=s['text'] if _digest(d['body'])==s['digest'] else _kept(d,s['n'],s['hits'])['text']),d) for s,d in live if not _holds_secret(d['title']+'\n'+_around(d.get('about') or d['body'],s['hits'],ASK_SENT))]
 if not isinstance(writer,dict): raise ValueError('writer is {computer, agent, model}')
 if not live: raise ValueError('There is nothing to write from: no source was found, or none is there any more')
 before=[r for r in rows[:-1] if r['question']][-2:]; of=lambda r: {*r['marks'].get('projects',[]),*([r['project']] if r['project'] else [])}
 ask={s['project'] for s,_ in live}|({row['project']} if row['project'] else set())|{p for r in before for p in of(r)}
 w=next((w for w in text_run_writers(owner,ask,sender=sender) if (w['computer'],w['agent'],w['model'])==(writer.get('computer'),writer.get('agent'),writer.get('model') or '')),None)
 if not w or row['project'] in w['not_for'] and row['project']: raise ValueError('That writer is not there now, or the rules keep this from it. Choose another one')
 sent=[(s,d) for s,d in live if s['project'] not in w['not_for']]
 if not sent: raise ValueError('The rules of the projects keep every source from this writer. Choose another one')
 may=lambda p: p not in w['not_for'] and (scope is None or not p or p in scope); before=[r for r in before if all(may(p) for p in of(r))]   # an answer written on your own computer does not go to a cloud with the next question
 with connect() as c: prompt=_prompt(c,row['question'],sent,before)
 projects=sorted({s['project'] for s,_ in sent}|({row['project']} if row['project'] else set())|{p for r in before for p in of(r)}); new=_new()
 marks=dict(row['marks'],sent=[s['n'] for s,_ in sent],projects=projects,left=len(live)-len(sent),writer=dict(label=w['label'],name=w['name'],agent=w['agent_name'],model=w['model'],local=w['local'])); marks.pop('why',None); marks.pop('ended',None)
 by={s['n']: s for s,_ in live}
 def link(c,run):   # with the run, or not at all
  if c.execute('DELETE FROM hub_answers WHERE id=? AND owner=?',(id,owner)).rowcount!=1: raise ValueError('No such question of yours')
  _put(c,dict(row,id=new,handoff=run,text='',marks=marks,sources=[by.get(s['n'],s) for s in row['sources']]))
 text_run_start(owner,sender,'answer',prompt,w,projects,link=link)
 return ask_get(owner,sender,new)
_REF=re.compile(r'(?i)\[\s*(?:sources?\s*)?#?(\d{1,2}(?:\s*(?:,|;|&|-|'+chr(0x2013)+r'|and|und|et|y)\s*(?:sources?\s*)?#?\d{1,2})*)\s*\]')
def _refs(m,among):
 out=[]
 for part in re.split(r'(?i)\s*(?:,|;|&|and|und|et|y)\s*',m.group(1)):
  ns=[int(x) for x in re.findall(r'\d+',part)]
  out+=range(ns[0],ns[1]+1) if len(ns)==2 and ns[0]<ns[1] else ns
 return list(dict.fromkeys(n for n in out if n in among))
def ask_plain(text,among):
 """A model's text as plain words: no link, picture or heading survives, and no number of a source that was not there."""
 text=text_clean(str(text or '')).replace('\r\n','\n').replace(chr(0x3010),'[').replace(chr(0x3011),']')
 text=re.sub(r'(?<=\d\])\s*[,;]\s*(?=\[\d)','',text)   # "[1], [2]"
 text=re.sub(r'!?\[([^\[\]\n]{0,300})\]\((?:[^()\s]|\([^()\s]*\))*(?:\s+"[^"\n]*")?\)',lambda m: '['+m.group(1)+']' if re.fullmatch(r'\s*\d{1,2}\s*',m.group(1)) else m.group(1),text)
 text=re.sub(r'(?m)^\s{0,3}(?:#{1,6}\s+|>\s?|```\w*\s*$)','',text); text=re.sub(r'\*\*(.+?)\*\*|__(.+?)__|`([^`\n]+)`',lambda m: m.group(1) or m.group(2) or m.group(3),text)
 text=_REF.sub(lambda m: ''.join(f'[{n}]' for n in _refs(m,among)),text)
 return re.sub(r'\n{3,}','\n\n',re.sub(r'[ \t]+(?=[.,;!?])','',re.sub(r'[ \t]{2,}',' ',text))).strip()
_SAYS_NOT=re.compile(r"(?i)\bsources?\b[^.]{0,40}\b(?:do(?:es)?n['"+chr(0x2019)+r"]t|do(?:es)? not|don't)\b[^.]{0,20}\b(?:say|mention|tell|cover|state|contain)")
_SENTENCE=re.compile(r'.+?(?:[.!?'+chr(0x2026)+r']["'+"'"+chr(0x201d)+chr(0x2019)+r')\]]*(?:\s*\[\d{1,2}\])*(?=\s|$)|['+chr(0x3002)+chr(0xff01)+chr(0xff1f)+r'](?:\s*\[\d{1,2}\])*|$)',re.S)
def ask_parts(text):
 """An answer in its paragraphs: [{item, says: [{text, n, plain}]}]. n: the sources a sentence names; plain: it names none and does not only say that they do not
 say, so the page marks it."""
 out=[]
 for line in text.split('\n'):
  if not line.strip(): continue
  m=re.match(r'\s*(?:[-*'+chr(0x2022)+r']|\d{1,2}[.)])\s+',line); says=[]; rest=line[m.end():] if m else line.strip()
  for s in (x.group(0).strip() for x in _SENTENCE.finditer(rest)):
   n=[int(x) for x in re.findall(r'\[(\d{1,2})\]',s)]; words=re.sub(r'\s*\[\d{1,2}\]','',s).strip()
   if says and (not words or re.search(r'(?:^|\s)(?:[A-Za-z]|e\.g|i\.e|etc|vs|bzw|z\.\s?B|Dr|Mr|Ms|No|approx|ca)\.$',says[-1]['text']) and not says[-1]['n']): says[-1].update(text=(says[-1]['text']+' '+words).strip(),n=says[-1]['n']+n)   # a number after the full stop, or "e.g."
   elif words: says.append(dict(text=words,n=n))
  for s in says: s['n']=list(dict.fromkeys(s['n'])); s['plain']=not s['n'] and not _SAYS_NOT.search(s['text'])
  if says: out.append(dict(item=bool(m),says=says))
 return out
def _written(c,run,text):
 """TEXT_DONE: the answer goes to the question that still waits for this very run; asked again or stopped meanwhile, there is none."""
 r=c.execute('SELECT id,marks FROM hub_answers WHERE handoff=? AND owner=?',(run['id'],run['owner'])).fetchone()
 if not r: return
 marks=json.loads(r['marks'])
 if not text: marks.update(why=run['why'],ended=run['state'])
 c.execute('UPDATE hub_answers SET text=?,marks=? WHERE id=?',(ask_plain(text,set(marks.get('sent',[]))) if text else '',json.dumps(marks,ensure_ascii=False),r['id']))
TEXT_DONE['answer']=_written

# ---- reading ----
def _turn(c,owner,sender,scope,r,names):
 out=[]
 for s in r['sources']:
  d,why=_live(c,owner,sender,scope,s); s=dict(s); same=bool(d) and _digest(d['body'])==s.pop('digest','')
  s.pop('digest',None); s.pop('part',None); s.update(kind_name=ASK_KINDS.get(s['kind'],''),project_name=names.get(s['project'],''),gone=why=='gone',hidden=why=='hidden',changed=bool(d) and not same)
  if s['hidden']: s.update(title='',text='',hits=[],project_name='',ref='',project='')   # they could read it then, and may not now
  out.append(s)
 m=r['marks']; text=r['text']; state,why=('answered','') if text else ('stopped','') if m.get('ended')=='stopped' else ('failed',m['why']) if m.get('why') else ('','')
 if text and any(p and (p not in names or (scope is not None and p not in scope)) for p in m.get('projects',[])): text,state,why='','failed','it was written from a project that you can no longer read'   # as its sources: only for who may read them now
 return dict(id=r['id'],question=r['question'],project=r['project'],project_name=names.get(r['project'],''),created=r['created'],sources=out,fixed=_fixed_now(m,scope,names),writer=m.get('writer'),left=m.get('left',0),state=state,why=why,parts=ask_parts(text),
  text=re.sub(r'\s*\[\d{1,2}\]','',text),removed=not r['question'])
def ask_get(owner,sender,id,stamp=''):
 """A question of yours (its id, or its conversation's) with the ones it follows and those that follow it: {thread, id (the last one), turns, busy, writers}. Each turn: question, sources (gone,
 changed or hidden say what became of one since), the state of its answer (waiting, working, answered, failed, stopped or '' for none asked for), parts of the
 answer. writers: who could write an answer to the last one now, each with left_out, how many of its sources the rules keep from it."""
 with connect() as c:
  text_look(c,time.time())
  if isinstance(id,str) and not c.execute('SELECT 1 FROM hub_answers WHERE id=? AND owner=?',(id,owner)).fetchone():   # a conversation keeps its id, a question that is looked up or answered anew gets a new one
   last=_thread(c,owner,id); id=last[-1]['id'] if last else id
  row=_row(c,owner,id); rows=_thread(c,owner,row['thread']); scope=text_scope(c,owner,sender); names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
  runs=[(r['id'],r['handoff']) for r in rows if r['handoff'] and not r['text'] and not r['marks'].get('why')]
 state={}
 for i,h in runs:
  try: state[i]=text_run_result(h)
  except ValueError: state[i]=dict(state='failed',why='What became of it is not kept any more')
 with connect() as c:
  rows=_thread(c,owner,row['thread'])   # an answer may have come in between
  turns=[_turn(c,owner,sender,scope,r,names) for r in rows]
 for t in turns:
  if not t['state'] and t['id'] in state: t.update(state=state[t['id']]['state'],why=state[t['id']]['why'])
 if not turns: raise ValueError('No such question of yours')
 last=turns[-1]; busy=last['state'] in ('waiting','working'); out=dict(thread=row['thread'],id=last['id'],turns=turns,busy=busy,writers=[] if busy or not last['sources'] else _who(owner,sender,rows[-1]))
 mark=hashlib.sha256(json.dumps(out,sort_keys=True).encode()).hexdigest()[:16]
 return dict(same=True,stamp=mark) if stamp and stamp==mark else dict(out,stamp=mark)
def _who(owner,sender,row):
 ps=[s['project'] for s in row['sources']]; out=[]
 for w in text_run_writers(owner,{*ps,*([row['project']] if row['project'] else [])},sender=sender):
  left=sum(p in w['not_for'] for p in ps)
  if left<len(ps) and not (row['project'] and row['project'] in w['not_for']): out.append(dict({k:w[k] for k in ('id','computer','agent','model','local','label')},left_out=left))
 return out
def ask_source(owner,sender,id,n):
 """One source of a question of yours, whole (up to 20,000 characters) as it is now: {kind_name, title, project_name, revision, at, text, cut, changed}; a file that
 changed since is shown at the revision it was found in, as long as that is kept. gone or hidden, with no text, when it is not there for you."""
 with connect() as c:
  row=_row(c,owner,id); s=next((s for s in row['sources'] if s['n']==n),None)
  if not s: raise ValueError('No such source')
  scope=text_scope(c,owner,sender); d,why=_live(c,owner,sender,scope,s)
  if not d: return dict(n=n,gone=why=='gone',hidden=why=='hidden',text='',title='' if why=='hidden' else s['title'])
  changed=_digest(d['body'])!=s['digest']; then=_file_doc(c,s['project'],s['ref'],s['revision']) if changed and s['kind']=='file' else None; d=then or d
  r=c.execute('SELECT name FROM projects WHERE id=?',(s['project'],)).fetchone() if s['project'] else None
 text=text_clean(d['body']); from hubstore.redact import redact
 return dict(n=n,kind=s['kind'],kind_name=ASK_KINDS[s['kind']],ref=s['ref'],project=s['project'],project_name=r['name'] if r else '',title=d['title'],revision=d['revision'],at=d['at'],hits=s['hits'],text=redact(text[:ASK_OPEN]),cut=len(text)>ASK_OPEN,changed=changed,older=bool(then),gone=False,hidden=False)
def asks_list(owner,limit=50):
 """Your questions, the newest first: {rows: [{id (of the last one), thread, title, count, at, state}], more}."""
 limit=max(1,min(int(limit),200)); out=[]
 with connect() as c:
  text_look(c,time.time())   # one that ended meanwhile waits no more
  rows=c.execute('SELECT id,thread,question,text,marks,handoff,created FROM hub_answers WHERE owner=? ORDER BY created DESC,id',(owner,)).fetchall(); by={}
  for r in rows: by.setdefault(r['thread'],[]).append(r)
  for t,rs in list(by.items())[:limit]:
   last=rs[0]; h=c.execute('SELECT status FROM prompt_handoffs WHERE id=?',(last['handoff'],)).fetchone() if last['handoff'] and not last['text'] else None
   out.append(dict(id=last['id'],thread=t,title=_cut(' '.join(rs[-1]['question'].split()),120) or 'A question whose words are no longer kept',count=len(rs),at=last['created'],
    state='answered' if last['text'] else {'pending':'waiting','claimed':'working'}.get(h['status'],'') if h else ''))
 return dict(rows=out,more=len(by)>limit)
def ask_stop(owner,sender,id):
 """Stop the answer that is being written. Returns the thread; what comes after that is not shown."""
 with connect() as c: row=_row(c,owner,id)
 got=text_run_stop(row['handoff']) if row['handoff'] else {'stopped':True}
 return dict(ask_get(owner,sender,id),stopping=bool(got.get('stopping')))
def ask_forget(owner,id):
 """Forget a question of yours with its follow-ups and answers, and the words of the quick tasks that carried them. A legal hold keeps its copy."""
 with connect() as c: rows=_thread(c,owner,_row(c,owner,id)['thread'])
 for r in rows:
  if r['handoff']: text_run_stop(r['handoff'])
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM hub_answers WHERE thread=? AND owner=?',(rows[0]['thread'],owner))
  for r in rows:
   if r['handoff']: c.execute("UPDATE prompt_handoffs SET prompt=?,reply=CASE WHEN reply IS NULL THEN NULL ELSE ? END WHERE id=? AND id IN (SELECT handoff FROM text_runs WHERE owner=?)",(RT_GONE,RT_GONE,r['handoff'],owner))
 return {'forgotten':len(rows)}
