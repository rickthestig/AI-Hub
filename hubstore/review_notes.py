"""Notes on a line of a change, sent together to the agent that made it (hub 1.243.0, docs/reviewing-changes.md).

A person reading a change (hubstore/review_guide.py) writes a note on one or more lines; it stays a draft of theirs until they send several at
once. Sending is what the hub already had: a waiting proposed change gets Request changes (hubstore/decision_inbox.py, the author reads it in
proposals_mine), and work of a board task goes back to its agent as a reply (hubstore/board.py board_task_reply), each note with its file, its
line and the lines around it. A change nobody answers for (your own save, a computer's own save) says so, and the notes can start a board task
instead, which obeys the board's own rules like any other item. Nothing is ever approved, declined or deployed by a note.

A note keeps the lines it was written on and up to three around them, so it finds its place in a newer version: the same lines (moved or not),
changed lines at the same place, or gone. For a sent note that is what became of it after the next version; for a draft it is where it shows.
Notes are private to their person; the message that was sent is on the change's own record. Tables: hubstore/review_store.py."""
import bisect, json, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.policy import Forbidden

RVN_NOTE_MAX=2000; RVN_LINES=40; RVN_WIDTH=300; RVN_AROUND=3; RVN_OPEN=300; RVN_SPOTS=400   # RVN_SPOTS: of lines that stand more often in a file than this, the ones nearest to the note are looked at
RVN_MESSAGE=4000   # what Request changes and a reply on the board take

def _rvn_text(v):
 from hubstore.board import _LONE
 return _LONE.sub(chr(0xfffd),v).replace('\x00','')
def _rvn_width(line): return _cut(line,RVN_WIDTH)

# ---- finding a place again ------------------------------------------------------------------------------------------------------------------
def rvn_lines(text):
 """A file ready to place notes in: its lines, and where each stands. Made once for all notes of a file."""
 if text is None: return None
 have=[_rvn_width(x) for x in text.splitlines()]; where={}
 for i,x in enumerate(have): where.setdefault(x,[]).append(i)
 return have,where
def _rvn_near(at,i):
 """At most RVN_SPOTS of these sorted places, the ones around i."""
 if len(at)<=RVN_SPOTS: return at
 lo=min(max(0,bisect.bisect_left(at,i)-RVN_SPOTS//2),len(at)-RVN_SPOTS); return at[lo:lo+RVN_SPOTS]
def _rvn_find(have,where,seq,i):
 """Where these lines stand together, looked up by the rarest of them; i: about where they were."""
 k,at=min(((k,where.get(x,())) for k,x in enumerate(seq)),key=lambda t:len(t[1]))
 return [j-k for j in _rvn_near(at,i+k) if j>=k and have[j-k:j-k+len(seq)]==seq]
def rvn_place(note,text):
 """Where a note's lines are in this text (or rvn_lines of it) now: {state: same, changed or gone, line, lines, now}. same: those lines, wherever
 they moved to; changed: what stands between the lines that stood around them; gone: neither is there."""
 if text is None: return dict(state='gone',line=0,lines=0,now=[])
 have,where=rvn_lines(text) if isinstance(text,str) else text; quote=note['quote']; above=note['above']; below=note['below']; n=len(quote); old=note['line']-1
 def near(i,m):   # how many of the lines around still stand right around
  a=sum(1 for k,x in enumerate(reversed(above)) if i-1-k>=0 and have[i-1-k]==x); b=sum(1 for k,x in enumerate(below) if i+m+k<len(have) and have[i+m+k]==x)
  return a+b
 spots=_rvn_find(have,where,quote,old) if quote else []
 if quote and min(len(where.get(x,())) for x in quote)>RVN_SPOTS:   # lines that stand everywhere: also where their neighbours still do, however far away
  spots+=[i+len(above) for i in _rvn_find(have,where,above+quote+below,old-len(above))]
  if above: spots+=[i+1 for i in _rvn_find(have,where,above[-1:]+quote,old-1)]
  if below: spots+=_rvn_find(have,where,quote+below[:1],old)
 if spots:
  best=max(spots,key=lambda i:(near(i,n),-abs(i+1-note['line'])))
  plain=all(len(x.strip())<4 for x in quote)   # a lone brace or an empty line is everywhere: it needs its neighbours too
  if not plain or near(best,n) or not (above or below): return dict(state='same',line=best+1,lines=n,now=[])
 solid=lambda xs: [x for x in xs if x.strip()]
 tops=[None]; ends=[None]
 if solid(above):
  k=len(above); x=solid(above)[-1]; tops=[i+k for i in _rvn_find(have,where,above,old-k)] or (len(x.strip())>3 and [i+1 for i in _rvn_near(where.get(x,[]),old-1)]) or [None]
 if solid(below):
  x=solid(below)[0]; ends=_rvn_find(have,where,below,old+n) or (len(x.strip())>3 and list(_rvn_near(where.get(x,[]),old+n))) or [None]
 pairs=[(t,e) for t in tops for e in ends[bisect.bisect_left(ends,t):bisect.bisect_right(ends,t+n+RVN_LINES)]] if tops[0] is not None and ends[0] is not None else []
 if pairs:
  t,e=min(pairs,key=lambda p:(abs(p[1]-p[0]-n),abs(p[0]+1-note['line'])))
  return dict(state='changed',line=t+1,lines=e-t,now=have[t:e][:RVN_LINES]) if e>t else dict(state='gone',line=0,lines=0,now=[])   # its neighbours stand side by side now
 if (len(solid(above))>1 or solid(above) and not solid(below)) and tops[0] is not None:   # only one side of it is still there
  t=min(tops,key=lambda x:abs(x+1-note['line']))
  if t<len(have): return dict(state='changed',line=t+1,lines=min(n,len(have)-t),now=have[t:t+n][:RVN_LINES])
 if (len(solid(below))>1 or solid(below) and not solid(above)) and ends[0] is not None:
  e=min(ends,key=lambda x:abs(x+1-note['line']-n))
  if e>0: return dict(state='changed',line=max(1,e-n+1),lines=min(n,e),now=have[max(0,e-n):e][:RVN_LINES])
 if have and not solid(above) and not solid(below): return dict(state='changed',line=1,lines=min(n,len(have)),now=have[:n])   # it was the whole file
 first=quote[0].strip() if quote else ''
 if len(first)>8:   # rewritten with its neighbours: the most alike line near where it stood
  import difflib
  lo=max(0,note['line']-60); like=[]
  for i in range(lo,min(len(have),note['line']+60)):
   m=difflib.SequenceMatcher(None,first,have[i].strip())
   if m.real_quick_ratio()>=0.75 and m.quick_ratio()>=0.75: like.append((m.ratio(),-abs(i+1-note['line']),i))   # the quick ones are never lower than the real one
  best=max(like,default=(0,0,0))
  if best[0]>=0.75: return dict(state='changed',line=best[2]+1,lines=min(n,len(have)-best[2]),now=have[best[2]:best[2]+n])
 return dict(state='gone',line=0,lines=0,now=[])

# ---- who answers ------------------------------------------------------------------------------------------------------------------------------
def _rvn_task_answer(c,t,s):
 """held: the board gives the agent nothing new while this version waits for a yes or no (hubstore/board.py), so it reads the notes once that
 version is declined. The page says so and offers it; a note never declines anything by itself."""
 if t['status']=='cancelled': return dict(how='none',to='',why='The board task that made this change was cancelled, so no agent answers on it.')
 waits=s['proposal'] and t['status'] in ('underway','review') and c.execute("SELECT 1 FROM change_proposals WHERE id=? AND state='open'",(s['proposal'],)).fetchone()
 return dict(how='task',to=f"the agent of the board task “{_cut(t['title'],80)}”",task=t['id'],why='',**(dict(held='change:'+s['proposal']) if waits else {}))
def rvn_answer(c,s,path=''):
 """Who a note on this file goes to: how is task (a reply on the board task that made it), change (Request changes to the author of the waiting
 change) or none, with why."""
 from hubstore.review_guide import rvg_task_of
 if s['kind'] in ('skill','memory'): return dict(how='none',to='',why='A waiting '+('skill version' if s['kind']=='skill' else 'memory change')+' has no agent that waits for an answer.')
 t=s.get('task')
 if t:
  now=c.execute('SELECT id,title,status FROM board_tasks WHERE id=?',(t['id'],)).fetchone()
  if now: return _rvn_task_answer(c,now,s)
 if s['proposal']:
  r=c.execute('SELECT state,who FROM change_proposals WHERE id=?',(s['proposal'],)).fetchone()
  if r and r['state']=='open': return dict(how='change',to=r['who'] or 'the author of this change',item='change:'+s['proposal'],why='')
  return dict(how='none',to='',why='This change was decided already, so its author no longer waits for an answer.')
 if s['kind']!='compare': return dict(how='none',to='',why='No agent waits for an answer on this change.')
 q='SELECT revision,key FROM file_versions WHERE project=? AND revision>? AND revision<=?'; args=[s['project'],s['a'],s['b']]
 r=c.execute(q+(' AND path=?' if path else '')+' ORDER BY revision DESC LIMIT 1',args+([path] if path else [])).fetchone()
 rev=r['revision'] if r else s['b']
 k=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(s['project'],rev)).fetchone()
 try: meta=json.loads(k[0]) if k else {}
 except ValueError: meta={}
 ev=str(meta.get('event_id') or ''); handoff=ev[5:] if ev.startswith('task-') else ev[7:].split('/')[0] if ev.startswith('worker-') else ''
 if not handoff:
  p=c.execute('SELECT id FROM change_proposals WHERE project=? AND revision=?',(s['project'],rev)).fetchone()
  h=c.execute('SELECT id FROM prompt_handoffs WHERE worker_proposal=?',(p[0],)).fetchone() if p else None
  handoff=h[0] if h else ''
 if not handoff:
  h=c.execute('SELECT id FROM prompt_handoffs WHERE project=? AND lease_saved=?',(s['project'],rev)).fetchone(); handoff=h[0] if h else ''
 t=rvg_task_of(c,handoff)
 if t: return _rvn_task_answer(c,t,s)
 key=(r['key'] if r else '') or ''; who=meta.get('model') or meta.get('device') or meta.get('auth') or ''
 return dict(how='none',to='',why=f'Revision {rev} was saved in the portal by a person, so no agent waits for an answer.' if key=='web' or not key and not who else
  f'Revision {rev} was saved directly{" by "+_cut(str(who),60) if who else ""}, not as work of the board, so no agent waits for an answer.')

# ---- the notes ----------------------------------------------------------------------------------------------------------------------------------
def _rvn_row(r):
 d=dict(r)
 for k in ('quote','above','below'):
  try: d[k]=[x for x in json.loads(d[k]) if isinstance(x,str)]
  except ValueError: d[k]=[]
 return d
def _rvn_view(c,s,r,texts):
 """One note as the page shows it, placed in this version of the change."""
 d=_rvn_row(r); key=(d['path'],d['side'])
 if key not in texts: texts[key]=rvn_lines(s['text'](d['path'],d['side'])) if s['known'](d['path'],d['side']) else None
 at=rvn_place(d,texts[key])
 out=dict(id=d['id'],path=d['path'],side=d['side'],line=d['line'],lines=d['lines'],note=d['note'],quote=d['quote'],state=d['state'],place=at,updated=d['updated'],file_gone=not s['known'](d['path'],d['side']))
 if d['state']=='sent':
  newer=s['version']!=d['sent_version'] and s['made']>d['sent']
  out.update(sent=d['sent'],sent_to=d['sent_to'],board_task=d['board_task'],outcome=at['state'] if newer else '')   # '' while the version it was sent on is the newest
 else: out['answer']=rvn_answer(c,s,d['path'])
 return out
def rvn_for(c,account,s):
 """This person's notes on this change: the drafts, the ones sent on it or on the same files of the project before this version, and the drafts
 left on a decided change of the same author (left: that change)."""
 _rvn_stuck(c,account); left=_rvn_left(c,account,s)
 rows=c.execute('SELECT * FROM review_notes WHERE account=? AND (scope=? OR (project<>? AND project=? AND state=?)) ORDER BY path,line,created',(account,s['scope'],'',s['project'],'sent')).fetchall()
 here={f[0] for f in s['files']}; texts={}; rows=[r for r in rows if r['scope']==s['scope'] or (r['path'] in here and r['sent']<s['made'])]+[r for r,_ in left.values()]
 if len(rows)>RVN_OPEN: rows=sorted(rows,key=lambda r:(r['state']=='sent',-r['sent']))[:RVN_OPEN]   # the drafts, then the ones sent last
 rows.sort(key=lambda r:(r['path'],r['line'],r['created']))
 return [dict(_rvn_view(c,s,r,texts),**(dict(left=left[r['id']][1]) if r['id'] in left else {})) for r in rows]
def _rvn_left(c,account,s):
 """{note id: (draft, {title, state})}: drafts of this person on a change by the same author in this project that was decided before they were sent.
 Nobody can open that change any more, so they show on what the author proposes next. A change that is still open keeps its own."""
 from hubstore.review_guide import _rvg_scope
 if not s['proposal'] or not s['scope'].startswith('change:'): return {}
 rows=c.execute("SELECT * FROM review_notes WHERE account=? AND project=? AND state='draft' AND scope<>? AND scope LIKE 'change:%' ORDER BY created",(account,s['project'],s['scope'])).fetchall()
 if not rows: return {}
 open_=set(); on={}; out={}
 for p in c.execute("SELECT * FROM change_proposals WHERE project=? AND key=? AND state IN ('open','landing')",(s['project'],s['key'])).fetchall(): open_.add(_rvg_scope(c,p)[0])
 for r in rows:
  if r['scope'] in open_: continue
  id=r['version'].partition(':')[2] or r['scope'][7:]
  if id not in on: on[id]=c.execute('SELECT title,state,key,created FROM change_proposals WHERE id=? AND project=?',(id,s['project'])).fetchone()
  p=on[id]
  if p and p['key']==s['key'] and p['created']<s['made']: out[r['id']]=(r,dict(title=_cut(p['title'],120),state=p['state']))
 return out
def review_drafts(items: list,_actor=None):
 """Admin (portal): how many of your notes on these Approvals items (change:, skill: or memory:) are not sent yet, asked before a yes or a no:
 {drafts}. An item that is gone counts none."""
 from hubstore.review_guide import _rvg_account,rvg_subject
 if not isinstance(items,list) or len(items)>200 or not all(isinstance(x,str) for x in items): raise ValueError('items is a list of up to 200 Approvals items')
 who=_rvg_account(_actor); ids=set()
 with connect() as c:
  for item in items:
   try: s=rvg_subject(c,_actor,item=item,load=False)
   except (ValueError,Forbidden): continue
   ids|={r['id'] for r in c.execute("SELECT id FROM review_notes WHERE account=? AND scope=? AND state='draft'",(who,s['scope'])).fetchall()}|set(_rvn_left(c,who,s))
 return dict(drafts=len(ids))
def _rvn_stuck(c,account):
 """Notes whose sending was cut off (the hub stopped in the middle) are drafts again after ten minutes."""
 at=time.time()-600
 if c.execute("SELECT 1 FROM review_notes WHERE account=? AND state='sending' AND updated<? LIMIT 1",(account,at)).fetchone():
  c.execute("UPDATE review_notes SET state='draft' WHERE account=? AND state='sending' AND updated<?",(account,at))
def _rvn_own(c,account,id):
 r=c.execute('SELECT * FROM review_notes WHERE id=? AND account=?',(id if isinstance(id,str) else '',account)).fetchone()
 if not r: raise ValueError('That note is not there any more')
 return r
def review_note_save(note: str,path: str='',line: int=0,lines: int=1,side: str='new',id: str='',item: str='',project_id: str='',a: int | None=None,b: int | None=None,task: str='',_actor=None):
 """Admin (portal): keep a note on a line of a change (named as in review_guide), or on up to 40 lines from `line` on: side new (the change's
 version, the default) or old (what it takes away). It is a draft of yours until review_notes_send. id: change that draft's words instead."""
 from hubstore.review_guide import _rvg_account,rvg_subject
 if not isinstance(note,str) or not note.strip(): raise ValueError('Write the note first')
 note=_rvn_text(note).strip()
 if len(note)>RVN_NOTE_MAX: raise ValueError(f'A note is at most {RVN_NOTE_MAX} characters: this one has {len(note)}')
 who=_rvg_account(_actor); now=time.time()
 with connect() as c:
  if id:
   c.execute('BEGIN IMMEDIATE'); r=_rvn_own(c,who,id)
   if r['state']!='draft': raise ValueError('That note was sent already: write a new one')
   c.execute('UPDATE review_notes SET note=?,updated=? WHERE id=?',(note,now,id)); return dict(id=id,saved=True)
  s=rvg_subject(c,_actor,item,project_id,a,b,task)
  for name,v,top in (('line',line,10**7),('lines',lines,RVN_LINES)):
   if not isinstance(v,int) or isinstance(v,bool) or not 1<=v<=top: raise ValueError(f'A note stands on 1 to {RVN_LINES} lines' if name=='lines' else 'line is a line number')
  if side not in ('new','old'): raise ValueError('side is new or old')
  if not isinstance(path,str) or not s['known'](path,side): raise ValueError('That file is not in this version of the change: open the change again')
  text=s['text'](path,side)
  if text is None: raise ValueError('That file is not text, or too large to put a note on a line')
  have=[_rvn_width(_rvn_text(x)) for x in text.splitlines()]
  if line+lines-1>len(have): raise ValueError(f'The file has {len(have)} line{"" if len(have)==1 else "s"} in this version: open the change again')
  c.execute('BEGIN IMMEDIATE')
  if c.execute("SELECT count(*) FROM review_notes WHERE account=? AND state='draft'",(who,)).fetchone()[0]>=RVN_OPEN: raise ValueError(f'You have {RVN_OPEN} notes not sent yet: send or delete some first')
  nid='rn_'+secrets.token_hex(8); i=line-1
  c.execute('INSERT INTO review_notes(id,account,scope,project,path,side,line,lines,quote,above,below,note,version,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
   (nid,who,s['scope'],s['project'],path,side,line,lines,json.dumps(have[i:i+lines]),json.dumps(have[max(0,i-RVN_AROUND):i]),json.dumps(have[i+lines:i+lines+RVN_AROUND]),note,s['version'],now,now))
  return dict(_rvn_view(c,s,_rvn_own(c,who,nid),{}),saved=True)
def review_note_delete(id: str,_actor=None):
 """Admin (portal): delete one of your notes. A note that was sent leaves only your own view: the message stays with whoever got it."""
 from hubstore.review_guide import _rvg_account
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_rvn_own(c,_rvg_account(_actor),id); c.execute('DELETE FROM review_notes WHERE id=?',(r['id'],)); return dict(deleted=True)

# ---- sending --------------------------------------------------------------------------------------------------------------------------------------
def _rvn_say(i,r,around):
 """One note in the message: its place, the lines with the ones around them, and the words."""
 d=_rvn_row(r); first=d['line']-min(around,len(d['above'])); rows=[]
 shown=(d['above'][-around:] if around else [])+d['quote']+(d['below'][:around] if around else [])
 for k,x in enumerate(shown): rows.append(f"{'>' if d['line']<=first+k<d['line']+d['lines'] else ' '} {first+k:>4} | {x}")
 where=f"line {d['line']}" if d['lines']==1 else f"lines {d['line']} to {d['line']+d['lines']-1}"
 return f"{i}. {d['path']}, {where}"+(' of the version before (a removed line)' if d['side']=='old' else '')+'\n'+'\n'.join(rows)+'\nNote: '+d['note']
def rvn_message(rows,room=RVN_MESSAGE,head=None):
 """The notes as one message within `room` characters: with two lines around each, then one, then none. Raises with how many would fit."""
 n=len(rows); top=head or f"{n} note{'' if n==1 else 's'} on your change. The numbers are lines of the version these were written on; > marks the lines meant."
 end='Go through every note. In your answer say for each one what you changed, or why you left it.'
 for around in (2,1,0):
  text='\n\n'.join([top]+[_rvn_say(i,r,around) for i,r in enumerate(rows,1)]+[end])
  if len(text)<=room: return text
 fit=0
 for k in range(1,n):
  if len('\n\n'.join([top]+[_rvn_say(i,r,0) for i,r in enumerate(rows[:k],1)]+[end]))>room: break
  fit=k
 raise ValueError(f'These {n} notes are too long for one message. The first {fit} fit: send those first, then the rest.' if fit else 'This note with its lines is too long for one message: shorten it, or put it on fewer lines.')
def _rvn_take(c,who,ids):
 if not isinstance(ids,list) or not 1<=len(ids)<=RVN_OPEN or not all(isinstance(x,str) for x in ids) or len(set(ids))!=len(ids): raise ValueError('Pick the notes to send')
 rows=[_rvn_own(c,who,i) for i in ids]
 if any(r['state']!='draft' for r in rows): raise ValueError('Some of these notes were sent already: look again')
 return sorted(rows,key=lambda r:(r['path'],r['line'],r['created']))
def _rvn_claim(ids,was,to):
 """Move notes from one state to another in one step, all or none, so a second press never sends them twice."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute(f"UPDATE review_notes SET state=?,updated=? WHERE state=? AND id IN ({','.join('?'*len(ids))})",(to,time.time(),was,*ids)).rowcount!=len(ids): c.execute('ROLLBACK'); return False
 return True
def review_notes_send(ids: list,item: str='',project_id: str='',a: int | None=None,b: int | None=None,task: str='',start_task: bool=False,_actor=None,_by_hand=False):
 """Admin (portal): send your notes on a change (named as in review_guide) together to the agent that made it: as Request changes to the author
 of a waiting proposed change, or as your reply on the board task whose work it is. Notes that go to different agents go as one message each.
 start_task: where nobody answers, put one item on the board made of these notes instead. Nothing is approved, declined or deployed. A note of a person who is
 signed in here (_by_hand, set by the hub) that reads like a rule is offered back as one (1.263.0, hubstore/lessons.py)."""
 from hubstore.admins import admin_may
 from hubstore.review_guide import _rvg_account,rvg_subject
 who=_rvg_account(_actor); role=(_actor or {}).get('role') or 'owner'
 with connect() as c:
  s=rvg_subject(c,_actor,item,project_id,a,b,task); rows=_rvn_take(c,who,ids); groups={}
  left=_rvn_left(c,who,s)
  if any(r['scope']!=s['scope'] and r['id'] not in left for r in rows): raise ValueError('Some of these notes belong to another change: look again')
  for r in rows:
   to=rvn_answer(c,s,r['path']); groups.setdefault((to['how'],to.get('task') or to.get('item') or ''),(to,[]))[1].append(r)
  project_name=(c.execute('SELECT name FROM projects WHERE id=?',(s['project'],)).fetchone() or {'name':''})['name'] if s['project'] else ''
 none=[r for (how,_),(_,rs) in groups.items() if how=='none' for r in rs]
 if none and not start_task: raise ValueError(next(to['why'] for (how,_),(to,_) in groups.items() if how=='none')+' Start a task from these notes instead.')
 if start_task: groups={('board',''):(dict(how='board',to='a new board item'),rows)}
 for how,need in (('task','board_task_reply'),('board','board_task_add'),('change','decision_request_changes')):
  if any(k[0]==how for k in groups) and not admin_may(role,need): raise Forbidden('Your admin role may read this change and keep notes, but an owner sends them to an agent')
 plan=[]
 for (how,_),(to,rs) in groups.items():
  head=f"{len(rs)} note{'' if len(rs)==1 else 's'} on {s['title']}{' of '+project_name if project_name else ''}. The numbers are lines of that version; > marks the lines meant." if how=='board' else None
  plan.append((how,to,rs,rvn_message(rs,8000 if how=='board' else RVN_MESSAGE,head)))   # every message fits before the first one goes
 if not _rvn_claim([r['id'] for r in rows],'draft','sending'): raise ValueError('These notes are being sent already')
 sent=[]; tasks=[]; offered=set()
 try:
  for how,to,rs,text in plan:
   board=''
   if how=='board':
    from hubstore.board import board_task_add
    got=board_task_add(_cut(f"Go through {len(rs)} note{'' if len(rs)==1 else 's'} on {s['title']}",200),text,s['project']); board=got['id']; tasks.append(board)
   elif how=='task':
    from hubstore.board import board_task_reply
    board_task_reply(to['task'],text); board=to['task']
   else:
    from hubstore.decision_inbox import decision_request_changes
    decision_request_changes(to['item'],to['item'],text,_actor=_actor)
   now=time.time()
   with connect() as c:
    c.execute(f"UPDATE review_notes SET state='sent',scope=?,sent=?,sent_to=?,sent_version=?,board_task=?,updated=? WHERE id IN ({','.join('?'*len(rs))})",(s['scope'],now,_cut(to['to'],200),s['version'],board,now,*[r['id'] for r in rs]))
    if _by_hand is True:   # each note by itself, never the message with the quoted lines of the change
     from hubstore.lessons import lessons_from_person
     offered|=set(lessons_from_person(c,s['project'],s['title'],[r['note'] for r in rs],'You (portal)' if not _actor else str(_actor.get('name') or 'admin'),now))
   sent+=[r['id'] for r in rs]
   if how=='task' and s['proposal']: _rvn_on_record(s,text,_actor)
 finally:
  left=[r['id'] for r in rows if r['id'] not in sent]
  if left: _rvn_claim(left,'sending','draft')
 return dict(sent=len(sent),to=[to['to'] for _,to,_,_ in plan],tasks=tasks,how=[how for how,_,_,_ in plan],held=next((to['held'] for _,to,_,_ in plan if to.get('held')),''),**({'offered':len(offered)} if offered else {}))
def _rvn_on_record(s,text,actor):
 """A board task's change that still waits for a yes: the decision's history says that changes were asked for, too."""
 try:
  from hubstore.decision_inbox import decision_request_changes
  decision_request_changes('change:'+s['proposal'],'change:'+s['proposal'],text,_actor=actor)
 except Exception: pass   # decided meanwhile, or the database was busy: the reply went and the notes are marked as sent, which is what counts
