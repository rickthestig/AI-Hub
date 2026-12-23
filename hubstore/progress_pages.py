"""Progress pages (hub 1.260.0; docs/progress-page.md): a read-only page that shows someone without an account how work stands. Tables:
hubstore/progress_store.py; the page: hubweb/progress_web.py; the portal's operations: hubweb/progress_ops.py.

The one idea: the page shows what an owner wrote for it, and states that keep themselves up to date. A step's words are fixed when an owner approves them; only
Not started, In progress, Waits and Done follow the board. It passes on no word from inside the hub by itself. What must hold here:
- progress_view is all the page gets, with the fixed keys PP_VIEW and PP_STEP. For it this module reads its own three tables, and of a board task only status,
  kind, when it was finished or went out, and the same of its tasks, by id; of a task for a person only what people_state says, its project and the day it is due.
  Never a word of either.
- Days, no hours: hours tell when somebody works. No number of saves, tasks, agents or people, and no failure: work that needs somebody is In progress.
- No page exists until an owner makes one with a fresh sign-in, and none opens while Pages people outside can open is off (meta share_links_on, as for share
  links). The hub tells nobody about a page.
- The address holds a random token (prg_..., 256 bits). Its SHA-256 finds the page; a copy sealed with the web token gives an owner the address again.

outward_words is the check for any words that go outside: a possible secret is refused, the name of a computer, a person or another project is asked about."""
import datetime, hashlib, re, secrets, sqlite3, threading, time, unicodedata
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.policy import Forbidden
from hubstore.redact import redact
from hubstore.admins import _owner_actor
from hubstore.lookups import _info
from hubstore.people_tasks import _pt_zone, people_open, people_state
from hubstore.progress_store import pp_forget
from hubstore.share_links import SL_VIEW_EVERY, _sl_by, _sl_on, _sl_owner_or_security, _sl_role, _sl_state
from hubstore import planted as _pt_planted
from hubstore import sealed as _pp_sealed
from hubstore import secret_checks as _pp_checks

PP_TOKEN='prg_'
PP_TOKEN_RE=re.compile(r'prg_[A-Za-z0-9_-]{40,64}')
PP_DAYS=(30,90,365)      # end choices; 0 is never
PP_DEFAULT_DAYS=90
PP_PROJECT_MAX=10; PP_MAX=50; PP_STEPS=40; PP_NOTES=50
PP_TITLE=100; PP_ABOUT=600; PP_WORDS=160; PP_NOTE=1500; PP_LABEL=80
PP_EVERY=60              # seconds a page that was worked out is kept
PP_STALE=30*86400        # with no change for this long, the owner's row says so
PP_PICK=200              # board items offered in the form
PP_ASKS=8                # names asked about with a sentence each; the rest are named in one line
PP_VIEW=('title','about','updated','note','notes','done','total','steps','expires')   # all the page ever gets; a test holds it to this
PP_STEP=('words','state','day','by')
PP_OFF='Pages people outside can open are off on this hub: an owner turns them on in Settings, Security, Access and API'
PP_WAIT=250              # milliseconds a visit waits for the database to write that it was there
_PP_LATER={}             # page: visits not written down yet, since the database was busy
_PP_KEPT={}; _PP_LOCK=threading.Lock()   # page: ((version, hash, end, updated), worked out at, view)

def _pp_hash(token): return 'progress:'+hashlib.sha256(token.encode()).hexdigest()
def _pp_purpose(id): return 'progress-page:'+id
def _pp_day(ts): return datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).strftime('%Y-%m-%d') if ts else ''
def _pp_forget_kept(id): _PP_KEPT.pop(id,None)

# ---- words for outside ------------------------------------------------------------------------------------------------------------------------------
def _pp_text(v,most,what,lines=False,need=False):
 """Plain text as a visitor may read it: no control, invisible or half characters, at most `most` long; refused when longer."""
 if v is None: v=''
 if not isinstance(v,str): raise ValueError(f'{what} is text')
 if len(v)>20*most+1000: raise ValueError(f'{what}: up to {most} characters')
 out=[]
 for ch in v.replace('\r\n','\n').replace('\r','\n'):
  kind=unicodedata.category(ch)
  if ch=='\n' or kind in ('Zl','Zp'): out.append('\n')
  elif ch=='\t' or kind=='Zs': out.append(' ')
  elif kind not in ('Cc','Cf','Cs','Co') and not _pt_planted._UNSEEN.match(ch): out.append(ch)
 v=''.join(out); v=re.sub(r'\n{3,}','\n\n','\n'.join(x.rstrip() for x in v.split('\n'))).strip() if lines else ' '.join(v.split())
 if need and not v: raise ValueError(f'{what} is empty')
 if len(v)>most: raise ValueError(f'{what}: up to {most} characters')
 return v
def _pp_names(c,project=''):
 """[(name, whether only as it is written, what it is)] of what a page should not name without a thought: computers, people of this hub, other projects."""
 out={}
 def add(name,what,exact=False):
  name=' '.join(str(name or '').split())
  if len(name)>2 and not name.isdigit(): out.setdefault(name,(exact,what))
 for r in c.execute("SELECT label,info FROM tokens WHERE substr(id,1,3)<>'ps_'").fetchall(): add(_info(r['info']).get('hostname'),'one of your computers'); add(r['label'],'one of your computers')
 for (name,) in c.execute('SELECT name FROM users').fetchall():
  add(name,'somebody on this hub')
  for part in str(name).split(): add(part,'somebody on this hub',True)   # a first name; as it is written, or every "will" and "mark" would ask
 for (name,) in c.execute("SELECT name FROM projects WHERE id<>? AND id NOT LIKE 'builtin-%'",(project,)).fetchall(): add(name,'another project of this hub')
 return [(n,exact,what) for n,(exact,what) in out.items()]
def _pp_outward(text,what,secret_names,names):
 text=str(text or ''); found=[(line,kind) for kind,line,_guess,_value in _pp_checks.find(text,prose=True,guesses=True,markers=False,names=secret_names)]
 found+=[(n+1,'password or key setting') for n,row in enumerate(text.split('\n')) if redact(row)!=row]   # stricter than a save: "Access token: abc" too
 if found: raise ValueError(f"{what}{f', line {min(found)[0]}' if chr(10) in text else ''}: this looks like a secret ({min(found)[1]}). Take it out or word it another way: everybody with the address could read it")
 out=[]
 for n,exact,w in sorted(names,key=lambda x:-len(x[0])):   # the longest first, and each taken out of the text: "server" is not asked about inside "server-2"
  if n.lower() not in text.lower(): continue
  text,hits=re.subn(r'(?<!\w)'+re.escape(n)+r'(?!\w)','\n',text,flags=0 if exact else re.I)
  if hits: out.append(dict(name=n,says=f"It says '{n}', {w}."))
 return out
def outward_words(c,text,what,project=''):
 """The check for words that people outside will read (what: what to call them in an answer, such as "The title"). Refuses a possible secret, with its place and
 never its value. Returns what an owner should be asked about, [{name, says}]: names of computers, people and other projects than `project`."""
 return _pp_outward(text,what,_pp_checks._declared(c,project),_pp_names(c,project))
def _pp_asked(c,project,texts):
 """The same for several texts, [(what, words)]: each name once."""
 secret_names,names=_pp_checks._declared(c,project),_pp_names(c,project); out=[]
 for what,words in texts:
  for a in _pp_outward(words,what,secret_names,names):
   if a not in out: out.append(a)
 more=[f"'{a['name']}'" for a in out[PP_ASKS:]]   # named as well, since a yes holds for them too
 return [a['says'] for a in out[:PP_ASKS]]+([f"And {len(more)} more name{'' if len(more)==1 else 's'} of this hub: {', '.join(more)}."] if more else [])
def _pp_let(asks,names_ok):
 if type(names_ok) is not bool: raise ValueError('names_ok is true or false')
 if asks and not names_ok: raise ValueError('These words name a computer, a person or another project of this hub. Look at the page first, or say that they may stay')

# ---- how a step stands ---------------------------------------------------------------------------------------------------------------------------------
_PP_OUT=('underway','review','needs_you','done')
def _pp_live(c,project,s,now):
 """(state, when it was done, day it is due, when it went out) of a step now, or None when the page leaves it out: cancelled, removed or of another project."""
 was=s['state']
 if s['kind']=='hand': return (s['state'],s['done_at'],'',None) if s['state']=='done' or not s['waits'] else (s['waits'],None,'',None)
 if s['kind']=='person':
  p=people_state(c,s['ref']); z=c.execute('SELECT project,tz,utc_offset FROM people_tasks WHERE id=?',(s['ref'],)).fetchone()
  if not p or z['project']!=project: return None
  if p['state']=='done': return 'done',min(p['finished'] or s['done_at'] or now,now),'',None
  day=''
  if p['due']:
   day=datetime.datetime.fromtimestamp(p['due'],_pt_zone(z)).strftime('%Y-%m-%d')   # the day where it was set: its first moment is the day before in UTC, east of Greenwich
  return s['waits'] or 'other',None,day,None
 r=c.execute('SELECT status,kind,finished,sent FROM board_tasks WHERE id=? AND project=?',(s['ref'],project)).fetchone()
 if not r or r['status']=='cancelled': return None
 if r['status']=='done': return 'done',min(r['finished'] or s['done_at'] or now,now),'',None
 kids=[tuple(x) for x in c.execute('SELECT status,sent FROM board_tasks WHERE product=?',(s['ref'],))] if r['kind']=='product' else []; sent=min([x[1] for x in kids if x[1]],default=None) if r['kind']=='product' else r['sent']
 if r['kind']=='product' and r['status']!='review': out=any(x[0] in _PP_OUT for x in kids)   # being broken into tasks is no start yet
 else: out=r['status']!='todo'
 return 'doing' if out or was in ('doing','done') else 'todo',None,'',sent if was=='todo' else None   # shown as started once, it never goes back to Not started: work that is sent back is In progress
def _pp_shown(c,page,steps,notes,now):
 """(what the page shows, [(step, its state now, when done)] for every step that turned, the ids of the steps left out)."""
 rows=[]; turned=[]; gone=[]; updated=page['updated']
 for s in steps:
  got=_pp_live(c,page['project'],s,now)
  if not got: gone.append(s['id']); continue
  state,at,by,sent=got; rows.append(dict(words=s['words'],state=state,day=_pp_day(at) if state=='done' else '',by=by))
  if s['kind']!='hand' and (state,at)!=(s['state'],s['done_at']):
   turned.append((s,state,at))
   if state!=s['state']: updated=max(updated,at if state=='done' else min(sent or now,now))   # a step that started: the day its work went out, not the day somebody looked
 said=[dict(words=n['words'],day=_pp_day(n['at'])) for n in notes]
 return dict(title=page['title'],about=page['about'],updated=_pp_day(updated),note=said[0] if said else None,notes=said[1:],done=sum(r['state']=='done' for r in rows),total=len(rows),
  steps=rows,expires=_pp_day(page['expires'])),turned,gone,updated
def _pp_steps_of(c,id): return [dict(r) for r in c.execute('SELECT * FROM progress_steps WHERE page=? ORDER BY n,id',(id,)).fetchall()]
def _pp_notes_of(c,id): return [dict(r) for r in c.execute('SELECT id,at,words FROM progress_notes WHERE page=? ORDER BY at DESC,id DESC',(id,)).fetchall()]

# ---- what an owner sends in ----------------------------------------------------------------------------------------------------------------------------------
def pp_new_step(s): return not (isinstance(s,dict) and s.get('id'))   # hubweb/progress_ops.py asks for a fresh sign-in by the same rule
def _pp_steps_in(c,project,steps,have,now):
 """The steps as an owner sent them, whole and in order, as rows. have: the page's own by id; one without an id is new. A board item, a task for a person and
 a kind stay what they were when the step was added."""
 if steps is None: steps=[]
 if not isinstance(steps,list): raise ValueError('steps is a list')
 if len(steps)>PP_STEPS: raise ValueError(f'At most {PP_STEPS} steps on a page')
 out=[]; seen=set(); open_people=None
 for n,s in enumerate(steps):
  if not isinstance(s,dict): raise ValueError('Each step is an object with words')
  words=_pp_text(s.get('words'),PP_WORDS,f'Step {n+1}',need=True); waits=s.get('waits') or ''
  if waits not in ('','you','other'): raise ValueError("waits is '', 'you' or 'other'")
  if pp_new_step(s):
   kind,ref=s.get('kind'),s.get('ref') or ''; row=dict(id='st_'+secrets.token_hex(8),kind=kind,ref=ref,state='todo',done_at=None)
   if kind not in ('board','person','hand') or not isinstance(ref,str): raise ValueError('kind is board, person or hand')
   if kind=='board' and not c.execute("SELECT 1 FROM board_tasks WHERE id=? AND project=? AND status<>'cancelled'",(ref,project)).fetchone(): raise ValueError(f'Step {n+1}: that is not on the board of this project any more')
   if kind=='person':
    if open_people is None: open_people={p['id'] for p in people_open(c,project)}
    if ref not in open_people: raise ValueError(f'Step {n+1}: that is no open task for a person in this project')
   if kind=='hand': row['ref']=''
  else:
   row=have.get(s['id']) if isinstance(s['id'],str) else None
   if not row: raise ValueError(f'Step {n+1} is not on this page any more: open the page again')
   row=dict(row); kind=row['kind']
  if row['id'] in seen or row['ref'] and (kind,row['ref']) in seen: raise ValueError(f'Step {n+1} is on the page twice')
  seen|={row['id'],(kind,row['ref'])}
  if kind=='hand':
   state=s.get('state') or row['state']
   if state not in ('todo','doing','done'): raise ValueError("state is 'todo', 'doing' or 'done'")
   row.update(state=state,done_at=(row['done_at'] or now) if state=='done' else None,waits=waits if state!='done' else '')
  else: row['waits']=(waits or 'other') if kind=='person' else ''
  row.update(n=n,words=words); out.append(row)
 for row in out:   # how each stands now is where it starts from, so nothing on the page looks like news that is not
  if row['kind']!='hand' and row['id'] not in have:
   got=_pp_live(c,project,row,now)
   if got: row['state'],row['done_at']=got[:2]
 return out
def _pp_days(v):
 if isinstance(v,bool) or not isinstance(v,int) or v and v not in PP_DAYS: raise ValueError('A page ends after 30, 90 or 365 days, or never (0)')
 return v
def _pp_end(days,now): return now+days*86400 if days else None
def _pp_texts(title,about,steps,note,old=None,had=()):
 """The words a visitor would read that nobody approved yet, each with what to call it: an unchanged one was asked about before."""
 out=[('The title',title,(old or {}).get('title')),('What it is',about,(old or {}).get('about')),*((f"Step {s['n']+1}",s['words'],had.get(s['id'],{}).get('words') if had else None) for s in steps),('The note',note,None)]
 return [(w,v) for w,v,was in out if v and v!=was]
def _pp_write_steps(c,page,project,rows,have):
 keep={r['id'] for r in rows}
 for id in have:
  if id not in keep: c.execute('DELETE FROM progress_steps WHERE id=?',(id,))
 for r in rows:
  if r['id'] in have: c.execute('UPDATE progress_steps SET n=?,words=?,state=?,done_at=?,waits=? WHERE id=?',(r['n'],r['words'],r['state'],r['done_at'],r['waits'],r['id']))
  else: c.execute('INSERT INTO progress_steps(id,page,project,n,words,kind,ref,state,done_at,waits) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],page,project,r['n'],r['words'],r['kind'],r['ref'],r['state'],r['done_at'],r['waits']))

# ---- the owners' side (hubweb/progress_ops.py) -------------------------------------------------------------------------------------------------------------------
def _pp_row(c,id):
 r=c.execute('SELECT * FROM progress_pages WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
 if not r: raise ValueError('That page is not here any more')
 return dict(r)
def _pp_board(c,project):
 """The board items and tasks of their own of a project, open ones first: what a page may show, by the board's own words. For an owner's picker alone."""
 from hubstore.board import _runs
 plain,args=_runs(False)
 return [dict(r) for r in c.execute(f"SELECT id,kind,title,status,created FROM board_tasks WHERE project=? AND status<>'cancelled' AND (kind<>'task' OR product='') AND {plain} "
  "ORDER BY CASE WHEN status='done' THEN 1 ELSE 0 END,CASE WHEN status='done' THEN -finished ELSE created END,id",(project,*args)).fetchall()]
def _pp_page_view(c,r,owner,board,now):
 steps=_pp_steps_of(c,r['id']); shown,_turned,gone,updated=_pp_shown(c,r,steps,[],now); refs={s['ref'] for s in steps}
 p=c.execute('SELECT p.name,f.archived FROM projects p LEFT JOIN project_flags f ON f.project=p.id WHERE p.id=?',(r['project'],)).fetchone()
 out=dict(id=r['id'],project=r['project'],project_name=p['name'] if p else '',archived=bool(p and p['archived']),title=r['title'],label=r['label'] if owner else '',state=_sl_state(r,now),expires=r['expires'],
  made=r['made'],by=r['by'],off=r['off'],off_by=r['off_by'],views=r['views'],last_view=r['last_view'],updated=updated,stale=now-updated>PP_STALE,done=shown['done'],total=shown['total'],left_out=len(gone))
 if not owner: return out   # a security admin or an auditor sees that it is there, by its title, not who it is for and not what else stands on it
 rows=iter(shown['steps'])
 return dict(out,about=r['about'],version=r['version'],can_copy=bool(r['sealed']),new=sum(b['created']>r['picked'] and b['id'] not in refs for b in board),
  steps=[dict(id=s['id'],kind=s['kind'],ref=s['ref'],words=s['words'],waits=s['waits'],gone=s['id'] in gone,state=s['state'] if s['kind']=='hand' else '',shows='' if s['id'] in gone else next(rows)['state']) for s in steps],
  notes=_pp_notes_of(c,r['id']))
def progress_pages_of(project,actor):
 role=_sl_role(actor); owner=role=='owner'; now=time.time()
 with connect() as c:
  if not isinstance(project,str): raise ValueError('project_id is text')
  p=c.execute('SELECT name FROM projects WHERE id=?',(project,)).fetchone() if project else None
  if project and not p: raise ValueError('Project not found')
  boards={}
  def board(pid):
   if pid not in boards: boards[pid]=_pp_board(c,pid) if owner else []
   return boards[pid]
  rows=c.execute(f"SELECT * FROM progress_pages{' WHERE project=?' if project else ''} ORDER BY made DESC,id",(project,) if project else ()).fetchall()
  out=dict(on=_sl_on(c),pages=[_pp_page_view(c,dict(r),owner,board(r['project']),now) for r in rows],may_make=owner,may_stop=role in ('owner','security'),max=PP_PROJECT_MAX,days=list(PP_DAYS),
   default_days=PP_DEFAULT_DAYS,limits=dict(title=PP_TITLE,about=PP_ABOUT,words=PP_WORDS,note=PP_NOTE,label=PP_LABEL,steps=PP_STEPS,notes=PP_NOTES))
  if project and owner:
   b=board(project); out['pick']=dict(name=p['name'],board=[dict(id=x['id'],item=x['kind']=='product',title=x['title'],done=x['status']=='done') for x in b[:PP_PICK]],more=max(0,len(b)-PP_PICK),people=people_open(c,project))
  return out
def _pp_draft(c,project,id,title,about,steps,note,days,now):
 """What a page would show with these words, before anything is kept: (page, steps, notes, the words nobody approved yet)."""
 old=_pp_row(c,id) if id else None; project=old['project'] if old else project
 if not old and not c.execute('SELECT 1 FROM projects WHERE id=?',(project,)).fetchone(): raise ValueError('Project not found')
 have={s['id']:s for s in _pp_steps_of(c,id)} if old else {}
 title=old['title'] if old and title is None else _pp_text(title,PP_TITLE,'The title',need=True); about=old['about'] if old and about is None else _pp_text(about,PP_ABOUT,'What it is',lines=True)
 rows=list(have.values()) if old and steps is None else _pp_steps_in(c,project,steps,have,now); note=_pp_text(note,PP_NOTE,'The note',lines=True)
 end=old['expires'] if old and days is None else _pp_end(_pp_days(PP_DEFAULT_DAYS if days is None else days),now)
 page=dict(project=project,title=title,about=about,expires=end,updated=old['updated'] if old else now); texts=_pp_texts(title,about,rows,note,old,have)
 if texts or old and [(r['id'],r['n'],r['state'],r['waits']) for r in rows]!=[(r['id'],r['n'],r['state'],r['waits']) for r in have.values()] or set(have)-{r['id'] for r in rows}: page['updated']=now
 return page,rows,([dict(id='',at=now,words=note)] if note else [])+(_pp_notes_of(c,id) if old else []),texts
def progress_preview_of(project,id,title,about,steps,note,days,actor):
 """(what the visitor would get, the sentences to ask the owner about). Refuses what making it would refuse."""
 _owner_actor(actor); now=time.time()
 with connect() as c:
  page,rows,notes,texts=_pp_draft(c,project,id,title,about,steps,note,days,now)
  return _pp_shown(c,page,rows,notes,now)[0],_pp_asked(c,page['project'],texts)
def _pp_address(c,id,by=None):
 """A new token for this page: what the database keeps of it, and the path that is told once here."""
 token=PP_TOKEN+secrets.token_urlsafe(32)
 try: kept=_pp_sealed.seal(token,_pp_purpose(id))
 except (ValueError,_pp_sealed.SealError): kept=''   # no web token file: the page works, but its address can only be copied now
 return _pp_hash(token),kept,'remote/progress/'+token
def _pp_answer(c,id,**more): return dict(page=_pp_page_view(c,_pp_row(c,id),True,_pp_board(c,_pp_row(c,id)['project']),time.time()),**more)
def progress_make_of(project,title,about,steps,note,label,days,names_ok,actor):
 _owner_actor(actor); label=_cut(redact(_pp_text(label,PP_LABEL,'Who it is for')),PP_LABEL); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _sl_on(c): raise Forbidden(PP_OFF)
  page,rows,notes,texts=_pp_draft(c,project,'',title,about,steps,note,days,now)
  if c.execute('SELECT count(*) FROM progress_pages WHERE project=?',(project,)).fetchone()[0]>=PP_PROJECT_MAX: raise ValueError(f'This project has {PP_PROJECT_MAX} pages already: remove one first')
  if c.execute('SELECT count(*) FROM progress_pages').fetchone()[0]>=PP_MAX: raise ValueError(f'This hub has {PP_MAX} pages already: remove one first')
  _pp_let(_pp_asked(c,project,texts),names_ok)
  id='pp_'+secrets.token_hex(8); hashed,kept,path=_pp_address(c,id)
  c.execute('INSERT INTO progress_pages(id,project,hash,sealed,title,about,label,made,by,expires,off,off_by,views,last_view,updated,picked,version) VALUES(?,?,?,?,?,?,?,?,?,?,NULL,?,0,NULL,?,?,1)',
   (id,project,hashed,kept,page['title'],page['about'],label,now,_sl_by(actor)[:120],page['expires'],'',now,now))
  _pp_write_steps(c,id,project,rows,{})
  for n in notes: c.execute('INSERT INTO progress_notes(id,page,project,at,words) VALUES(?,?,?,?,?)',('pn_'+secrets.token_hex(8),id,project,now,n['words']))
  return _pp_answer(c,id,path=path)
def _pp_change(c,id,**sets):
 c.execute(f"UPDATE progress_pages SET {','.join(k+'=?' for k in sets)} WHERE id=?",(*sets.values(),id)); _pp_forget_kept(id)
def progress_set_of(id,title,about,label,days,on,steps,version,names_ok,actor):
 _owner_actor(actor); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_pp_row(c,id)
  if version is not None and version!=r['version']: raise ValueError('Conflict: this page changed since you opened it, so nothing was saved. Open it again')
  page,rows,_notes,texts=_pp_draft(c,r['project'],id,title,about,steps,'',days,now); _pp_let(_pp_asked(c,r['project'],texts),names_ok)
  sets=dict(title=page['title'],about=page['about'],expires=page['expires'],updated=page['updated'])
  if label is not None: sets['label']=_cut(redact(_pp_text(label,PP_LABEL,'Who it is for')),PP_LABEL)
  if on is not None:
   if on is not True: raise ValueError('on is true, or left out: progress_off turns a page off')
   if not _sl_on(c): raise Forbidden(PP_OFF)
   sets.update(off=None,off_by='')
  if steps is not None: _pp_write_steps(c,id,r['project'],rows,{s['id'] for s in _pp_steps_of(c,id)}); sets['picked']=now
  _pp_change(c,id,version=r['version']+1,**sets); return _pp_answer(c,id)
def progress_note_of(id,words,note,names_ok,actor):
 """Write a note, or with note (its id) put other words in its place, or take it away when there are none."""
 _owner_actor(actor); words=_pp_text(words,PP_NOTE,'The note',lines=True,need=not note); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_pp_row(c,id); old=None
  if note:
   old=c.execute('SELECT at,words FROM progress_notes WHERE id=? AND page=?',(note,id)).fetchone() if isinstance(note,str) else None
   if not old: raise ValueError('That note is not on this page any more')
  elif c.execute('SELECT count(*) FROM progress_notes WHERE page=?',(id,)).fetchone()[0]>=PP_NOTES: raise ValueError(f'This page has {PP_NOTES} notes already: take an old one away first')
  if words and not (old and old['words']==words): _pp_let(_pp_asked(c,r['project'],[('The note',words)]),names_ok)
  if old: c.execute('DELETE FROM progress_notes WHERE id=?',(note,))
  if words: c.execute('INSERT INTO progress_notes(id,page,project,at,words) VALUES(?,?,?,?,?)',(note or 'pn_'+secrets.token_hex(8),id,r['project'],old['at'] if old else now,words))
  _pp_change(c,id,updated=now); return _pp_answer(c,id)
def progress_renew_of(id,actor):
 _owner_actor(actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _pp_row(c,id); hashed,kept,path=_pp_address(c,id); _pp_change(c,id,hash=hashed,sealed=kept); return _pp_answer(c,id,path=path)
def progress_copy_of(id,actor):
 _owner_actor(actor)
 with connect() as c: r=_pp_row(c,id)
 if not r['sealed']: raise ValueError('The hub kept no copy of this address: make a new one')
 try: token=_pp_sealed.unseal(r['sealed'],_pp_purpose(id))
 except _pp_sealed.SealError: raise ValueError("The hub's web token changed since this address was made, so it cannot show it again: make a new one") from None
 return dict(id=id,path='remote/progress/'+token,state=_sl_state(r))
def progress_off_of(id,actor):
 _sl_owner_or_security(actor,'turn a page off')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_pp_row(c,id)
  if not r['off']: _pp_change(c,id,off=time.time(),off_by=_sl_by(actor)[:120])
 return dict(id=id,state='off')
def progress_remove_of(id,actor):
 _sl_owner_or_security(actor,'remove a page')
 with connect() as c: c.execute('BEGIN IMMEDIATE'); _pp_row(c,id); pp_forget(c,'id=?',(id,))
 _pp_forget_kept(id); return dict(removed=id)

# ---- what the address answers (hubweb/progress_web.py) ----------------------------------------------------------------------------------------------------------
def _pp_find(c,token):
 """The page this token opens now, else None: unknown, replaced, off, ended, the switch for pages outside off, or its project gone."""
 if not isinstance(token,str) or not PP_TOKEN_RE.fullmatch(token): return None
 r=c.execute('SELECT * FROM progress_pages WHERE hash=?',(_pp_hash(token),)).fetchone()
 if not r or _sl_state(r)!='on' or not _sl_on(c) or not c.execute('SELECT 1 FROM projects WHERE id=?',(r['project'],)).fetchone(): return None
 return dict(r)
def progress_view(token,seen=True):
 """All that a progress page shows (PP_VIEW, PP_STEP), or None when the address opens nothing now. seen: count this visit; when it was and which page, nothing else."""
 from hubstore import demo
 if demo.on(): return None
 now=time.time(); turned=[]; updated=0
 with connect() as c:
  r=_pp_find(c,token)
  if not r: return None
  want=(r['version'],r['hash'],r['expires'],r['updated']); kept=_PP_KEPT.get(r['id'])
  if kept and kept[0]==want and 0<=now-kept[1]<PP_EVERY: view=kept[2]
  else:
   with _PP_LOCK:   # two visitors at once work it out one after the other
    view,turned,_gone,updated=_pp_shown(c,r,_pp_steps_of(c,r['id']),_pp_notes_of(c,r['id']),now)
    if len(_PP_KEPT)>200: _PP_KEPT.clear()
    _PP_KEPT[r['id']]=(want,now,view)
 _pp_write_down(r,turned,updated,seen,now); return view
def _pp_write_down(r,turned,updated,seen,now):
 """What a visit leaves: that it was there, and which steps turned. A page is read while a save holds the database too, so this waits a moment only: a visit is then
 counted with the next one, and a step is written down the next time the page is worked out."""
 with _PP_LOCK: n=_PP_LATER.pop(r['id'],0)+bool(seen)
 if not n and not turned and updated<=r['updated']: return
 try:
  with connect() as c:
   c.execute(f'PRAGMA busy_timeout={PP_WAIT}')
   try:
    c.execute('BEGIN IMMEDIATE')
    for s,state,at in turned: c.execute('UPDATE progress_steps SET state=?,done_at=? WHERE id=? AND state=?',(state,at,s['id'],s['state']))
    if updated>r['updated']: c.execute('UPDATE progress_pages SET updated=? WHERE id=? AND updated<?',(updated,r['id'],updated))
    if n: c.execute('UPDATE progress_pages SET views=views+?,last_view=CASE WHEN last_view IS NULL OR last_view<? THEN ? ELSE last_view END WHERE id=?',(n,now-SL_VIEW_EVERY,now,r['id']))
   finally: c.execute('PRAGMA busy_timeout=30000')   # the connection goes back to its thread as it was (hubstore/db.py)
 except sqlite3.OperationalError:
  with _PP_LOCK: _PP_LATER[r['id']]=_PP_LATER.get(r['id'],0)+n
