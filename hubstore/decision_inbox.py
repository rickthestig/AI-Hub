"""The decision inbox (hub 1.174.0; P0 DECISION-INBOX of the ranked proposals, docs/orchestration-roadmap.md; docs/decision-inbox.md).

Home's "Needs your attention" groups gain one review page per incident: everything waiting in Approvals that is about the same thing (the
same repair, the same project's deploy, the same ask repeated) is one entry, with how many times it came. The page shows the evidence (the
diff, a repair's failing and passing runs), the risk, the cost (the cost ledger's attempts behind it), who decides and the next safe action.

Defer keeps the page and the revision it was looked at on. When a newer revision arrives meanwhile, the page says so and that the earlier
verification no longer counts (the repair's own guard refuses the old yes: hubstore/maint_fix.py). Reject declines the incident's waiting items
through the ordinary Approvals no. The page lives at #decision/<key> in the portal, so it survives a sign-in (keep-place.js) and a reconnect.

New tables only; plain SQL. The incident pages are kept when their items are decided, so a link to one still opens and says what happened."""
import json, re, time
from hubstore.db import connect
from hubstore.formats import _cut

DEFER_HOURS=(1,24*14,24)   # low, high, default
PAGE_DIFF_CHARS=40000

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS di_pages(key TEXT PRIMARY KEY,project TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL,what TEXT NOT NULL DEFAULT '',
  first_seen REAL NOT NULL,last_seen REAL NOT NULL,state TEXT NOT NULL DEFAULT 'open',deferred_until REAL,looked_revision INTEGER,
  looked_at REAL,by TEXT NOT NULL DEFAULT '',updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS di_items(item TEXT PRIMARY KEY,key TEXT NOT NULL,seen REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS di_items_key ON di_items(key,seen);
 CREATE TABLE IF NOT EXISTS di_events(key TEXT NOT NULL,at REAL NOT NULL,what TEXT NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS di_events_key ON di_events(key,at);
 ''')

_NUM=re.compile(r'\d+')
def _norm(s): return ' '.join(_NUM.sub('#',str(s or '').lower()).split())[:120]
def _key(item):
 """The incident an Approvals item belongs to."""
 rep=item.get('repair') if isinstance(item.get('repair'),dict) else None
 if item.get('kind')=='change' and rep and rep.get('id'): return 'repair:'+rep['id']
 if item.get('kind')=='deploy': return 'deploy:'+(item.get('project') or '')
 if item.get('kind') in ('change','clash','git'): return item['id']
 if item.get('kind')=='plan': return 'plan:'+item['board_id']   # 1.264.0: one page, whatever version its plan has
 return f"{item.get('kind')}:{item.get('project') or ''}:{_norm(item.get('what') or item.get('title'))}"

def _latest(c,project):
 if not project: return None
 r=c.execute('SELECT revision FROM projects WHERE id=?',(project,)).fetchone()
 return r['revision'] if r else None
def _fold(c,waiting,now):
 """Record every waiting item under its incident (once), and return {key: [items newest first]}."""
 groups={}
 for it in waiting:
  k=_key(it); groups.setdefault(k,[]).append(it)
  c.execute('INSERT OR IGNORE INTO di_items(item,key,seen) VALUES(?,?,?)',(it['id'],k,now))
 for k,items in groups.items():
  items.sort(key=lambda x:x.get('at') or 0,reverse=True); top=items[0]
  c.execute('''INSERT INTO di_pages(key,project,kind,what,first_seen,last_seen,updated) VALUES(?,?,?,?,?,?,?)
   ON CONFLICT(key) DO UPDATE SET what=excluded.what,last_seen=excluded.last_seen''',
   (k,top.get('project') or '',top.get('kind') or '',_cut(top.get('what') or top.get('title') or '',300),now,now,now))
 return groups
def _seen(c,k): return c.execute('SELECT count(*) FROM di_items WHERE key=?',(k,)).fetchone()[0]
def _page_row(c,k):
 r=c.execute('SELECT * FROM di_pages WHERE key=?',(k,)).fetchone()
 return dict(r) if r else None
def _state(c,page,waiting_items,now):
 """open, deferred (until a time), or once nothing waits: approved, declined or gone (from the Approvals record)."""
 if waiting_items:
  if page['state']=='deferred' and (page['deferred_until'] or 0)>now: return 'deferred'
  return 'open'
 ids=[r['item'] for r in c.execute('SELECT item FROM di_items WHERE key=?',(page['key'],))]
 if ids:
  q=','.join('?'*len(ids))
  d=c.execute(f'SELECT decision FROM approval_decisions WHERE item IN ({q}) ORDER BY at DESC,id DESC LIMIT 1',ids).fetchone()
  if d: return d['decision'] if d['decision'] in ('approved','declined') else 'gone'
 return 'gone'
def _invalidated(c,page,items):
 """Why an earlier look no longer counts, or ''. A newer revision arrived after the page was looked at or deferred, or the repair's
 verification is not on the latest revision any more."""
 latest=_latest(c,page['project'])
 why=[]
 if page['looked_revision'] is not None and latest is not None and latest>page['looked_revision']:
  why.append(f"Revision {latest} arrived after you looked at this on revision {page['looked_revision']}: the earlier verification no longer counts")
 for it in items:
  rep=it.get('repair') if isinstance(it.get('repair'),dict) else None
  if rep and rep.get('state')=='verified' and latest is not None and rep.get('verified_on') not in (None,latest):
   why.append(f"The repair was verified on revision {rep.get('verified_on')}; the project is at {latest} now, so a yes is refused until it is verified again")
 return ' '.join(dict.fromkeys(why))

def decision_inbox():
 """Admin: what waits on you, one entry per incident: the newest item, how many times it came (repeats), its state (open or deferred until
 a time) and whether a newer revision made an earlier look void. deferred entries are listed apart. Opening an entry: decision_page(key)."""
 from hubstore.approvals import approvals_inbox
 inbox=approvals_inbox(); now=time.time(); out=[]; later=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  groups=_fold(c,inbox.get('waiting') or [],now)
  for k,items in groups.items():
   page=_page_row(c,k); st=_state(c,page,items,now); top=items[0]
   if page['state']=='deferred' and st=='open': c.execute("UPDATE di_pages SET state='open',updated=? WHERE key=?",(now,k))
   e=dict(key=k,kind=top.get('kind'),project=top.get('project') or '',project_name=top.get('project_name') or '',what=_cap(page['what']),
          asked_by=top.get('asked_by') or '',items=[i['id'] for i in items],waiting=len(items),repeats=max(0,_seen(c,k)-1),
          first_seen=page['first_seen'],state=st,deferred_until=page['deferred_until'] if st=='deferred' else None,
          invalidated=_invalidated(c,page,items),repair=top.get('repair'))
   (later if st=='deferred' else out).append(e)
 out.sort(key=lambda e:e['first_seen']); later.sort(key=lambda e:e['deferred_until'] or 0)
 return dict(incidents=out,deferred=later,count=len(out))

def _cap(s): return s[:1].upper()+s[1:]   # 1.307.0: a title starts with a capital
def _find(c,key):
 page=_page_row(c,key)
 if not page:
  r=c.execute('SELECT key FROM di_items WHERE item=?',(key,)).fetchone()   # an Approvals item id also opens its incident
  if r: page=_page_row(c,r['key'])
 if not page: raise ValueError('No such decision: it may never have waited here')
 return page
def decision_page(key: str):
 """Admin: one incident's review page: its items (still waiting or decided), evidence (the change's files and diff, a repair's failing and
 passing runs), risk, cost (cost ledger attempts behind it), who decides, the next safe action, and its history. key: the incident's key or
 any of its Approvals item ids."""
 from hubstore.approvals import approvals_inbox
 inbox=approvals_inbox(); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  groups=_fold(c,inbox.get('waiting') or [],now)
  page=_find(c,key); k=page['key']; items=groups.get(k,[])
  st=_state(c,page,items,now); inval=_invalidated(c,page,items); latest=_latest(c,page['project'])
  homes=c.execute('SELECT count(*) FROM homes WHERE project=?',(page['project'],)).fetchone()[0] if page['project'] else 0
  history=[dict(at=r['at'],what=r['what'],by=r['by']) for r in c.execute('SELECT * FROM di_events WHERE key=? ORDER BY at',(k,))]
  all_items=[r['item'] for r in c.execute('SELECT item FROM di_items WHERE key=? ORDER BY seen DESC',(k,))]
  if all_items:   # 1.307.0: the yes or no itself, from the record of Approvals, so that a decided page says when and by whom
   history+=[dict(at=r['at'],what=('Approved' if r['decision']=='approved' else 'Declined')+(' by '+r['decided_by'] if r['decided_by'] else ''),by=r['decided_by']) for r in c.execute(
    f"SELECT at,decision,decided_by FROM approval_decisions WHERE item IN ({','.join('?'*len(all_items))}) ORDER BY at,id",all_items)]
   history.sort(key=lambda h:h['at'])
  cost=_cost(c,[i['id'] for i in items] or all_items)
 top=items[0] if items else None
 evidence=_evidence(top) if top else {}
 risk=[]
 if top:
  if top.get('stale'): risk.append(f"The change was made on revision {top.get('base_revision')}; the project is at {top.get('latest')} now")
  if top.get('removes'): risk.append(f"It removes {top['removes']} file(s)")
  if evidence.get('conflicts'): risk.append('It no longer applies cleanly: a yes becomes a clash to settle')
  kc=top.get('contracts') if isinstance(top.get('contracts'),dict) else None
  if kc and kc.get('breaks'): risk.append('It breaks the contract of '+', '.join(b['project'] for b in kc['breaks']))
  if kc and kc.get('unverified'): risk.append('Not checked against '+', '.join(kc['unverified'])+' (no contract file or rehearsal)')
  pk=top.get('packages') if isinstance(top.get('packages'),dict) else None
  if pk and pk['state']!='fine': risk.append(pk['line'])   # 1.272.0
  rep=top.get('repair') if isinstance(top.get('repair'),dict) else None
  if rep and rep.get('state')!='verified': risk.append('The repair is not verified ('+(rep.get('words') or rep.get('state') or '')+'): a yes is refused')
  if top.get('kind') in ('change','git','deploy'):
   risk.append('Approving deploys it by the project\'s own rules' if homes else 'Nothing deploys: the project has no home computer')
 if inval: risk.insert(0,inval)
 return dict(key=k,kind=page['kind'],board_task=(top or {}).get('board_task') or '',project=page['project'],what=_cap(page['what']),state=st,latest_revision=latest,
             looked_revision=page['looked_revision'],deferred_until=page['deferred_until'] if st=='deferred' else None,
             items=[dict(id=i['id'],what=i.get('what') or i.get('title') or '',at=i.get('at'),asked_by=i.get('asked_by') or '',**({'asked_changes':i['asked_changes']} if i.get('asked_changes') else {}),**({'revision':i['revision']} if i.get('kind')=='deploy' and i.get('revision') else {})) for i in items],
             earlier_items=[x for x in all_items if x not in {i['id'] for i in items}],repeats=max(0,len(all_items)-1),
             evidence=evidence,risk=risk,cost=cost,owner=dict(asked_by=(top or {}).get('asked_by') or '',decides=_decider(top)),
             next=_next(st,top,inval,evidence),invalidated=inval,history=history)

def _evidence(item):
 out={}
 if item.get('kind')=='change':
  try:
   from hubstore.reviews import review_diff
   d=review_diff(item['id']); left=PAGE_DIFF_CHARS; files=[]
   for f in d.get('files') or []:
    diff=f.get('diff') or ''; cut=len(diff)>left
    files.append(dict(path=f.get('path'),status=f.get('status'),diff=diff[:max(0,left)],truncated=bool(f.get('truncated') or cut))); left-=len(diff)
   out.update(files=files,conflicts=d.get('conflicts') or [],body=_cut(d.get('body') or '',4000))
   if isinstance(item.get('contracts'),dict): out['contracts']=item['contracts']   # 1.177.0: who a contract change breaks
   if isinstance(item.get('packages'),dict): out['packages']=item['packages']   # 1.272.0: what its new packages are
  except Exception as e: out['diff_error']=_cut(str(e),200)
  rep=item.get('repair') if isinstance(item.get('repair'),dict) else None
  if rep and rep.get('id'):
   try:
    from hubstore.maint_fix import maint_fix_view
    v=maint_fix_view(item['project'],rep['id'])
    out['repair']=dict(id=rep['id'],state=rep.get('state'),words=rep.get('words'),failure=v.get('failure'),test=v.get('test'),suite=v.get('suite'))
   except Exception as e: out['repair']=dict(id=rep['id'],error=_cut(str(e),200))
 elif item.get('kind')=='plan': out['summary']=_cut('Its tasks: '+'; '.join(item.get('titles') or [])+('; and more' if item.get('tasks',0)>len(item.get('titles') or []) else ''),1200)   # 1.264.0
 else:
  out['summary']=_cut(item.get('what') or '',600)
 return out
def _cost(c,ids):
 """The cost ledger's attempts behind the incident's change proposals (the board work that wrote them)."""
 props=[i.split(':',1)[1] for i in ids if i.startswith('change:')]
 if not props: return dict(attempts=0,note='No board work is linked to this decision.')
 try:
  q=','.join('?'*len(props))
  hs=[r['id'] for r in c.execute(f'SELECT id FROM prompt_handoffs WHERE worker_proposal IN ({q})',props)]
  if not hs: return dict(attempts=0,note='No board work is linked to this decision.')
  q=','.join('?'*len(hs))
  rows=[dict(r) for r in c.execute(f'SELECT state,estimate,cost FROM cl_attempts WHERE handoff IN ({q})',hs)]
 except Exception: return dict(attempts=0,note='The cost ledger has no record of it.')
 return dict(attempts=len(rows),settled=round(sum(r['cost'] or 0 for r in rows if r['state']=='settled'),6),
             unknown=sum(1 for r in rows if r['state']!='settled'),estimated=round(sum(r['estimate'] or 0 for r in rows),6))
def _decider(item):
 if not item: return ''
 if item.get('kind')=='plan': return 'You, or another owner of the hub'
 return 'You, or a maintainer of the project where maintainers decide' if item.get('kind') in ('change','clash') else 'You (the hub\'s owner or an approver)'
def _next(state,item,inval,evidence):
 if state in ('approved','declined','gone'): return 'Nothing: it was '+('approved' if state=='approved' else 'declined' if state=='declined' else 'settled or withdrawn elsewhere')+'.'
 if not item: return 'Nothing waits.'
 if item.get('kind')=='plan': return 'Open the plan, change what you like, then start it. Nothing of it is on the board before that.'
 rep=item.get('repair') if isinstance(item.get('repair'),dict) else None
 if inval and rep: return 'Wait for the repair to be verified again on the latest revision (Verify again on the repair), then decide.'
 if inval: return 'Look again: something changed since you last looked. Then approve or decline.'
 if rep and rep.get('state')!='verified': return 'Wait for the verification; declining is safe now.'
 if item.get('packages') and item['packages']['holds'] and item['packages']['state']=='looking': return 'Wait a moment: its new packages are being looked at. Declining is safe now.'   # 1.272.0
 if evidence.get('conflicts'): return 'Decline, or approve to settle it as a clash.'
 return 'Approve or decline. Deferring keeps the page and its place.'

def _event(c,k,what,by,now): c.execute('INSERT INTO di_events(key,at,what,by) VALUES(?,?,?,?)',(k,now,_cut(what,300),str(by)[:64]))
def decision_defer(key: str,hours: int=DEFER_HOURS[2],by: str='web'):
 """Admin: put an incident aside for some hours (1 to 336, default 24). It leaves the list until then, and remembers the revision it was
 looked at on, so a newer revision shows on the page when you come back."""
 lo,hi,_d=DEFER_HOURS
 if isinstance(hours,bool) or not isinstance(hours,int) or not lo<=hours<=hi: raise ValueError(f'hours is {lo} to {hi}')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  page=_find(c,key); k=page['key']; rev=_latest(c,page['project'])
  c.execute("UPDATE di_pages SET state='deferred',deferred_until=?,looked_revision=?,looked_at=?,by=?,updated=? WHERE key=?",(now+hours*3600,rev,now,str(by)[:64],now,k))
  _event(c,k,f'Deferred for {hours} hour(s) on revision {rev}' if rev is not None else f'Deferred for {hours} hour(s)',by,now)
 return decision_page(k)
def decision_looked(key: str,by: str='web'):
 """Admin: the page was opened and read: remember the revision it was looked at on (no other change)."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  page=_find(c,key); rev=_latest(c,page['project'])
  if page['looked_revision']!=rev:
   c.execute('UPDATE di_pages SET looked_revision=?,looked_at=?,updated=? WHERE key=?',(rev,now,now,page['key']))
 return dict(key=page['key'],looked_revision=rev)
def decision_reopen(key: str,by: str='web'):
 """Admin: bring a deferred incident back now."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  page=_find(c,key)
  c.execute("UPDATE di_pages SET state='open',deferred_until=NULL,updated=? WHERE key=?",(now,page['key']))
  _event(c,page['key'],'Brought back',by,now)
 return decision_page(page['key'])
def decision_note(key: str,what: str,by: str='web'):
 """Admin: add a line to the incident's history (what was decided elsewhere, why it waits)."""
 if not isinstance(what,str) or not what.strip(): raise ValueError('what is a line of text')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); page=_find(c,key); _event(c,page['key'],what.strip(),by,now)
 return decision_page(page['key'])

# ---- hub 1.207.0 (UX-20): Request changes -----------------------------------------------------------------------------------------------
# A reviewer sends the author of a waiting change a message of its own, apart from the private note on the page and apart from approving or
# declining: the change keeps waiting. The author reads it in proposals_mine (feedback); the decision's history says it was sent.
with connect() as _c:
 _c.execute('CREATE TABLE IF NOT EXISTS cr_feedback(proposal TEXT NOT NULL,at REAL NOT NULL,by TEXT NOT NULL,message TEXT NOT NULL)')
 _c.execute('CREATE INDEX IF NOT EXISTS cr_feedback_p ON cr_feedback(proposal,at)')
CR_FEEDBACK_MAX=4000
def decision_request_changes(key: str,item: str,message: str,_actor=None,_by_hand=False):
 """Admin (portal): ask the author of a waiting proposed change (item change:<id> of the decision `key`) for changes, with `message` (1 to
 4000 characters, composed for them; a private note is never sent). The change keeps waiting: nothing is approved, declined or deployed.
 Returns who it went to. What reads like a rule in the words of a person who is signed in here (_by_hand, set by the hub) is offered back as one
 (1.263.0, hubstore/lessons.py)."""
 if not isinstance(message,str) or not message.strip(): raise ValueError('Write the message to send to the author')
 if len(message)>CR_FEEDBACK_MAX: raise ValueError(f'A message is at most {CR_FEEDBACK_MAX} characters')
 if not isinstance(item,str) or not item.startswith('change:'): raise ValueError('Request changes works on a proposed change (change:...)')
 ref=item[7:]; now=time.time(); by='You (portal)' if not _actor else str(_actor.get('name') or 'admin')
 with connect() as c:
  r=c.execute('SELECT state,key FROM change_proposals WHERE id=?',(ref,)).fetchone()
  if not r or r['state']!='open': raise ValueError('That change is no longer waiting: it may have been decided or withdrawn')
  if r['key']=='web': raise ValueError('The hub made this change for a person here, so nobody would read the message: decline it, and make it again with other choices')   # 1.271.0 (hubstore/take_out.py)
 try:
  with connect() as c: _find(c,key)
 except ValueError: decision_page(item)   # gathers a waiting change into its decision first, as opening its page does
 with connect() as c:
  page=_find(c,key)
  r=c.execute('SELECT * FROM change_proposals WHERE id=?',(ref,)).fetchone()
  if not r or r['state']!='open': raise ValueError('That change is no longer waiting: it may have been decided or withdrawn')
  if not c.execute('SELECT 1 FROM di_items WHERE key=? AND item=?',(page['key'],item)).fetchone(): raise ValueError('That change is not part of this decision')
  c.execute('INSERT INTO cr_feedback(proposal,at,by,message) VALUES(?,?,?,?)',(ref,now,_cut(by,120),message.strip()))
  _event(c,page['key'],'Changes requested from '+(r['who'] or 'the author')+': '+_cut(message.strip(),120),by,now)
  offered=[]
  if _by_hand is True:
   from hubstore.lessons import lessons_from_person
   offered=lessons_from_person(c,r['project'],r['title'] or 'a proposed change',[message.strip()],by,now)
  return dict(sent=True,to=r['who'] or 'the author',key=page['key'],item=item,at=now,**({'offered':len(offered)} if offered else {}))   # offered: 1.263.0, how many rules wait in Lessons
def cr_asked(c,ids):
 """{proposal: {at, times}} for those of these waiting changes whose author was asked for changes."""
 out={}
 for i in range(0,len(ids),200):
  part=ids[i:i+200]
  for r in c.execute(f"SELECT proposal,max(at) AS at,count(*) AS n FROM cr_feedback WHERE proposal IN ({','.join('?'*len(part))}) GROUP BY proposal",part): out[r['proposal']]=dict(at=r['at'],times=r['n'])
 return out
def cr_feedback_for(c,proposal):
 """The messages sent to the author of one proposed change, oldest first."""
 try: return [dict(at=r['at'],by=r['by'],message=r['message']) for r in c.execute('SELECT * FROM cr_feedback WHERE proposal=? ORDER BY at',(proposal,))]
 except Exception: return []
