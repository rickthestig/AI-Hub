"""Tasks for people (hub 1.259.0; docs/tasks-for-people.md): something a person does, given to yourself, to somebody on this hub or to somebody without an
account, with a date if it has one, and work of agents that waits until it is done. Tables: hubstore/people_store.py.

What must hold here:
- The words of a person's task are for people. No key, no MCP tool and no model gets them: not in the board, search with a key, Ask the hub, start pages, the
  trail or an alert in a chat channel. One thing goes to an agent, and only when somebody wrote it for that: the answer, to the work that waited for it, quoted.
- Work that waits is held by the board's own pause (board_paused, by 'person'), written in the same transaction, so an older hub holds it too. It goes on when
  the task is done, or when a person presses Resume (work you paused as well: Resume ends your pause, a second one lets it go). Saying "I can't" or cancelling does not let it go.
- Being done starts nothing by itself: the work then meets the project's policy, budget, pause and routing like any other.
- Nobody outside this hub is written to. An alert about somebody without an account goes to who gave them the task.

people_add_in, people_state and people_open are for the hub's other parts (a door for work from outside, a page that shows progress)."""
import contextlib, datetime, json, re, secrets, time
import hubstore.people_store   # noqa: F401  (its tables)
from hubstore import board as _bd
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _multi_user
from hubstore.notify_send import notify_event
from hubstore.places import place
from hubstore.people_store import pt_hub_says
from hubstore.secret_checks import secret_gate, with_secrets
from hubstore.undo import undo_keep, undo_kind, undo_put, undo_rows

PT_OPEN_MAX=500; PT_WORDS=200; PT_MORE=4000; PT_ANSWER=2000; PT_NAME=80; PT_AHEAD=5*366*86400
_PT_HALF=re.compile('['+chr(0)+chr(0xD800)+'-'+chr(0xDFFF)+']')   # half of a character, or a null: no database keeps one
_PT_DAY=re.compile(r'(\d{4})-(\d\d)-(\d\d)(?:[T ](\d\d):(\d\d))?')
PT_WORK_MAX=50; PT_NEWS=2*86400; PT_DONE_MINE=10
PT_GONE_TASK='That task is not here any more'
with connect() as c:   # once: the person_tasks alert reaches the destinations that have the board's (a person's own: those that hear of their agents), as weekly_digest.py did for its own
 c.execute('BEGIN IMMEDIATE')
 if not c.execute("SELECT 1 FROM meta WHERE key='notify_person_tasks'").fetchone():
  for table,like in (('notify_targets','board'),('notify_person_targets','asking')):
   for r in c.execute(f'SELECT id,events FROM {table}').fetchall():
    try: had=json.loads(r['events'])
    except ValueError: continue
    if isinstance(had,list) and like in had and 'person_tasks' not in had: c.execute(f'UPDATE {table} SET events=? WHERE id=?',(json.dumps(had+['person_tasks']),r['id']))
  c.execute("INSERT INTO meta(key,value) VALUES('notify_person_tasks','[\"person_tasks\"]')")
 c.execute('COMMIT')

# ---- what is given in ----------------------------------------------------------------------------------------------------------------------------
def _pt_text(v,most,name,cut=False,lines=True):
 """A text cleaned and held to `most` characters: refused when longer, or cut (words from outside, which nobody is there to shorten)."""
 if v is None: v=''
 if not isinstance(v,str): raise ValueError(f'{name} is text')
 v=_PT_HALF.sub(chr(0xFFFD),v).replace('\r\n','\n').replace('\r','\n'); v=v.strip() if lines else ' '.join(v.split())
 if len(v)>most:
  if not cut: raise ValueError(f'{name}: up to {most} characters')
  v=_cut(v,most-1)
 return v
def _pt_zone(r):
 from hubstore.routines import _zone
 if not r['tz'] and r['utc_offset'] is not None: return datetime.timezone(datetime.timedelta(minutes=r['utc_offset']))   # a browser that knows no name for its zone
 return _zone(r['tz'],r['utc_offset'])[0]
def _pt_tz(tz,utc_offset):
 from hubstore.routines import TZ_RE, _tzdata, _zone
 if not isinstance(tz,str) or (tz and not TZ_RE.fullmatch(tz)): raise ValueError('tz is a time zone name such as Europe/Berlin or America/New_York')
 if utc_offset is not None and (isinstance(utc_offset,bool) or not isinstance(utc_offset,int) or not -14*60<=utc_offset<=14*60): raise ValueError('utc_offset is minutes east of UTC, from -840 to 840')
 if tz and tz.upper()!='UTC':
  zone,_,note=_zone(tz,utc_offset)
  if zone is datetime.timezone.utc or (note and _tzdata()): raise ValueError('Unknown time zone: '+tz)
 return tz,utc_offset
def _pt_due(due,tz,utc_offset,now):
 """(due, due_time) of a date ("2027-01-08") or a date and time ("2027-01-08T14:00") in the task's own zone; (None, 0) without one."""
 if due in (None,''): return None,0
 m=_PT_DAY.fullmatch(due) if isinstance(due,str) else None
 try: day=datetime.date(*map(int,m.group(1,2,3))); hour,minute=(int(m[4]),int(m[5])) if m[4] else (0,0); at=datetime.datetime(day.year,day.month,day.day,hour,minute,tzinfo=_pt_zone(dict(tz=tz,utc_offset=utc_offset)))
 except (AttributeError,TypeError,ValueError): raise ValueError('due is a date such as 2027-01-08, or a date and time such as 2027-01-08T14:00')
 try: moment=at.timestamp()
 except (OverflowError,ValueError,OSError): raise ValueError('Pick a day in the next five years')
 if m[4] and moment<=now or not m[4] and day<datetime.datetime.fromtimestamp(now,at.tzinfo).date(): raise ValueError('That time has passed: pick a later one, or none')
 if moment>now+PT_AHEAD: raise ValueError('Pick a day in the next five years')
 return moment,int(bool(m[4]))
def _pt_reads(c,person,project):
 """Whether this person (their row) may read the project: a member does, and a co-owner reads all."""
 from hubstore.admins import _role
 from hubstore.users import _effective
 return not project or _role(c,person['id'])=='owner' or bool(_effective(c,person,project))
def _pt_who(c,who,who_name,project):
 """(who, who_name) checked: '' the hub's own account, a person's id, or 'name' with a name for somebody without an account."""
 if not isinstance(who,str): raise ValueError("who is '', a person's id, or 'name'")
 if who=='': return '',''
 if who=='name':
  name=_pt_text(who_name,PT_NAME,'The name',lines=False)
  if not name: raise ValueError('Say who it is for')
  return 'name',name
 if not _multi_user(c): raise ValueError('This hub is for one person: give it to yourself, or to somebody without an account')
 p=c.execute('SELECT * FROM users WHERE id=?',(who,)).fetchone()
 if not p: raise ValueError('That person is not on this hub')
 if p['disabled']: raise ValueError(f"{p['name']} can't sign in now: give it to someone else")
 if not _pt_reads(c,dict(p),project):
  name=c.execute('SELECT name FROM projects WHERE id=?',(project,)).fetchone()[0] or project
  raise ValueError(f"{p['name']} isn't in {name}. Add {p['name']} there, or leave the project out")
 return who,''
def _pt_project(c,project):
 if not isinstance(project,str): raise ValueError('project_id is text')
 if project and not c.execute('SELECT 1 FROM projects WHERE id=?',(project,)).fetchone(): raise ValueError('Project not found')
 return project

# ---- for the hub's other parts -------------------------------------------------------------------------------------------------------------------
def people_add_in(c,by,words,more='',who='',who_name='',due=None,tz='',project='',*,by_name='',utc_offset=None,remind=True,now=None):
 """Give a person a task, inside the caller's transaction, with every check here; returns its id. by: '' the hub's own account, a co-owner's id, or
 'outside:<id>' for what came in from outside (by_name: what people see it called; its words are cut to fit, a person's are refused when too long). who: '', a person's id,
 or 'name' with who_name. due: '2027-01-08' or '2027-01-08T14:00' in tz (utc_offset, minutes east of UTC, where the hub has no time zone data). The person is
 told by the next look (people_tick). Possible secrets in the text are the caller's to look for, before its transaction (secret_checks.secret_gate)."""
 now=now or time.time(); outside=isinstance(by,str) and by.startswith('outside:')
 if not isinstance(by,str) or by and not outside and not c.execute('SELECT 1 FROM users WHERE id=?',(by,)).fetchone(): raise ValueError('Who gives it?')
 words=_pt_text(words,PT_WORDS,'What',outside,lines=False); more=_pt_text(more,PT_MORE,'More',outside)
 if not words: raise ValueError('Say what there is to do')
 if type(remind) is not bool: raise ValueError('remind is true or false')
 project=_pt_project(c,project); who,who_name=_pt_who(c,who,who_name,project); tz,utc_offset=_pt_tz(tz,utc_offset); due,timed=_pt_due(due,tz,utc_offset,now)
 if c.execute("SELECT count(*) FROM people_tasks WHERE state IN ('open','back')").fetchone()[0]>=PT_OPEN_MAX: raise ValueError(f'{PT_OPEN_MAX} tasks for people are open: finish or cancel some first')
 id='pt_'+secrets.token_hex(6)
 c.execute('INSERT INTO people_tasks(id,project,words,more,who,who_name,by_user,by_name,due,due_time,due_set,tz,utc_offset,remind,state,made,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
  (id,project,words,more,who,who_name,by,_pt_text(by_name,PT_NAME,'by_name',True,lines=False),due,timed,now,tz,utc_offset,int(remind),'open',now,now))
 return id
def people_state(c,id):
 """How a person's task stands, without a word of it: {state: 'open' or 'done', due, finished} (seconds since 1970, or None), or None when it was cancelled or is
 gone. One that came back ("I can't") is open: somebody still has to do it. due without a time is the start of that day."""
 r=c.execute('SELECT state,due,finished FROM people_tasks WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
 if not r or r['state']=='cancelled': return None
 return dict(state='done' if r['state']=='done' else 'open',due=r['due'],finished=r['finished'])
def people_open(c,project):
 """The open tasks for people of a project ('' those without one), soonest first: [{id, words}]. For an owner's own picker alone: these are personal words."""
 return [dict(id=r['id'],words=r['words']) for r in c.execute("SELECT id,words FROM people_tasks WHERE project=? AND state IN ('open','back') ORDER BY due IS NULL,due,made",(project or '',)).fetchall()]

def people_due(c,now,end,viewer=''):
 """The open tasks for people whose day is before end, late ones too, soonest first (hub 1.262.0: for the seven days, the digests and the calendar feed): [{id, words, who,
 who_label, project, project_name, day, time, due, late, zone}]. Personal words: the caller shows them to an owner alone, or shows none."""
 rows=[dict(r) for r in c.execute("SELECT * FROM people_tasks WHERE state='open' AND due IS NOT NULL AND due<=? ORDER BY due,made",(end+86400,)).fetchall()]
 if not rows: return []
 names=_pt_names(c); projects={x['id']:x['name'] for x in c.execute('SELECT id,name FROM projects').fetchall()}
 return [dict(id=r['id'],words=r['words'],who=r['who'],who_label=_pt_called(r['who'],viewer,names,r['who_name']),project=r['project'],project_name=projects.get(r['project'],''),due=r['due'],zone=r['tz'],**{k:v for k,v in _pt_when(r,now).items() if k!='days'}) for r in rows]
def people_due_count(c,now,who=None,days=0):
 """(due by today or within `days` more days, how many of them are late), of everybody's open tasks or of one person's ('' the hub's own account). Numbers only."""
 got=[_pt_when(dict(r),now) for r in c.execute("SELECT * FROM people_tasks WHERE state='open' AND due IS NOT NULL AND due<=?"+(' AND who=?' if who is not None else ''),(now+(days+2)*86400,*((who,) if who is not None else ()))).fetchall()]
 got=[w for w in got if w['days']<=days]; return len(got),sum(w['late'] for w in got)

# ---- one task ------------------------------------------------------------------------------------------------------------------------------------
def _pt_get(c,id):
 r=c.execute('SELECT * FROM people_tasks WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
 if not r: raise ValueError(PT_GONE_TASK)
 return dict(r)
def _pt_put(c,id,now,**f):
 f=dict(f,updated=now); c.execute(f"UPDATE people_tasks SET {','.join(k+'=?' for k in f)} WHERE id=?",(*f.values(),id))
def _pt_day(r):
 """(its day, the zone) of a task with a date."""
 zone=_pt_zone(r); return datetime.datetime.fromtimestamp(r['due'],zone).date(),zone
def _pt_when(r,now):
 """What people see of its date: day and time as written, days from today (in its own zone, less than 0 once that day is over) and whether it is late."""
 if r['due'] is None: return dict(day='',time='',days=None,late=False)
 day,zone=_pt_day(r); days=(day-datetime.datetime.fromtimestamp(now,zone).date()).days
 return dict(day=day.isoformat(),time=datetime.datetime.fromtimestamp(r['due'],zone).strftime('%H:%M') if r['due_time'] else '',days=days,late=now>=r['due'] if r['due_time'] else days<0)
def _pt_said(r,now):
 """The same in words, for an alert: "due tomorrow", "3 days late"."""
 w=_pt_when(r,now); at=' at '+w['time'] if w['time'] else ''
 if w['days'] is None: return ''
 if w['days']<0: return f"{-w['days']} day{'' if w['days']==-1 else 's'} late"
 if w['late']: return 'was due'+at
 if w['days']<2: return ('due tomorrow' if w['days'] else 'due today')+at
 d=datetime.date.fromisoformat(w['day']); return f"due on {d:%a} {d.day} {d:%b}{at}"
def _pt_can(c,user):
 """Whether this account can sign in to its tasks now: the hub's own always; a person's on a hub for several people while they are not turned off."""
 if user=='': return True
 r=c.execute('SELECT disabled FROM users WHERE id=?',(user,)).fetchone() if user!='name' and _multi_user(c) else None
 return bool(r) and not r['disabled']
def _pt_giver(c,r):
 """Who gave it and hears of it: a co-owner while they are one, else the hub's own account (also for what came from outside)."""
 from hubstore.admins import _role
 return r['by_user'] if r['by_user'] and _role(c,r['by_user'])=='owner' else ''
def _pt_told(c,id): return {x[0] for x in c.execute('SELECT what FROM people_told WHERE task=?',(id,)).fetchall()}
def _pt_names(c): return {x['id']:x['name'] for x in c.execute('SELECT id,name FROM users').fetchall()}
def _pt_called(user,viewer,names,name=''):
 if user=='name': return name or 'Somebody'
 if user==viewer: return 'You'
 return names.get(user,'A removed person') if user else 'The hub account'
def _pt_from(r,viewer,names): return 'From outside: '+(r['by_name'] or 'a door that is gone') if r['by_user'].startswith('outside:') else _pt_called(r['by_user'],viewer,names)
def _pt_work(c,ids):
 """{task: [board work that still waits for it]}. Work somebody resumed is not in it, before the background look writes that down."""
 out={}
 for at in range(0,len(ids),400):
  part=ids[at:at+400]
  for x in c.execute(f"""SELECT w.task,t.id,t.title,t.kind,t.status FROM people_waits w JOIN board_tasks t ON t.id=w.work JOIN board_paused p ON p.task=w.work
    WHERE w.state='waits' AND w.task IN ({','.join('?'*len(part))}) AND t.status NOT IN ('done','cancelled') ORDER BY t.created""",part).fetchall():
   out.setdefault(x['task'],[]).append(dict(id=x['id'],title=x['title'],item=x['kind']=='product',status=x['status']))
 return out
def _pt_views(c,rows,viewer,now):
 names=_pt_names(c); projects={x['id']:x['name'] for x in c.execute('SELECT id,name FROM projects').fetchall()} if any(r['project'] for r in rows) else {}
 from hubstore.person_steps import ps_waits_for
 work=_pt_work(c,[r['id'] for r in rows]); flows=ps_waits_for(c,[r['id'] for r in rows]); multi=_multi_user(c); off={x[0] for x in c.execute('SELECT id FROM users WHERE disabled IS NOT NULL').fetchall()}
 return [dict(id=r['id'],words=r['words'],more=r['more'],state=r['state'],who=r['who'],who_name=r['who_name'],who_label=_pt_called(r['who'],viewer,names,r['who_name']),mine=r['who']==viewer,
  away=r['who'] not in ('','name') and (not multi or r['who'] in off or r['who'] not in names),by_label=_pt_from(r,viewer,names),by_mine=r['by_user']==viewer,yours=r['state']=='back' and _pt_giver(c,r)==viewer,outside=r['by_user'].startswith('outside:'),
  project=r['project'],project_name=projects.get(r['project'],r['project']),**_pt_when(r,now),zone=r['tz'],remind=bool(r['remind']),answer=r['answer'],why=r['why'],hub_says=r['state']=='back' and bool(r['why']) and 'gone' in _pt_told(c,r['id']),waits=work.get(r['id'],[]),flow=flows.get(r['id'],''),
  made=r['made'],updated=r['updated'],finished=r['finished']) for r in rows]
def _pt_view(c,id,viewer,now): return _pt_views(c,[_pt_get(c,id)],viewer,now)[0]

# ---- board work that waits for one ------------------------------------------------------------------------------------------------------------------
def _pt_hold(c,task,work,now):
 """Hold this board task or item for that person's task: only what has not gone out yet (of an item under way, its tasks that have not)."""
 t=_bd._row(c,work)
 if t['status']!='todo' and not (t['kind']=='product' and t['status']=='underway') or t['handoff'] and t['kind']=='task': raise ValueError(f"Only work still in To do can wait for a person: {_cut(t['title'],80)}")
 p=c.execute('SELECT by FROM board_paused WHERE task=?',(work,)).fetchone()
 if p and p[0] not in ('person','web'): raise ValueError(f"{_cut(t['title'],80)} is held by its flow or a takeover: that lets it go, not a person's task")
 c.execute("INSERT INTO people_waits(task,work,since,state) VALUES(?,?,?,'waits') ON CONFLICT(task,work) DO UPDATE SET state='waits',since=excluded.since",(task,work,now))
 c.execute("INSERT OR IGNORE INTO board_paused(task,at,by) VALUES(?,?,'person')",(work,now))
 _bd._set(c,work,now); _bd._event(c,work,'Waits for a person before it goes out: set by you',now)
def _pt_release(c,task,how,now,only=None):
 """The work that waits for this task goes on (how: done, or cancelled or let_go without the person), unless another person's task holds it too or you paused it
 yourself. Returns how much of it was let go."""
 n=0
 for (work,) in c.execute("SELECT work FROM people_waits WHERE task=? AND state='waits'",(task,)).fetchall():
  if only is not None and work not in only: continue
  c.execute('UPDATE people_waits SET state=? WHERE task=? AND work=?',(how,task,work))
  if c.execute("SELECT 1 FROM people_waits WHERE work=? AND state='waits'",(work,)).fetchone(): continue
  if not c.execute("DELETE FROM board_paused WHERE task=? AND by='person'",(work,)).rowcount: continue
  t=c.execute('SELECT * FROM board_tasks WHERE id=?',(work,)).fetchone()
  if not t: continue
  n+=1; _bd._set(c,work,now,**({'note':''} if t['note'] in (_bd.WAITS_PERSON,_bd.WAITS_PERSON_ITEM) else {}))
  c.execute('UPDATE board_tasks SET note=? WHERE product=? AND note=?',('',work,_bd.WAITS_PERSON_ITEM))
  _bd._event(c,work,"The person's task is done: it goes on" if how=='done' else "It goes on without the person's task: set by you",now)
 return n
def _pt_waits(c,task,waits,now):
 """Make this list of board ids what waits for the task."""
 if not isinstance(waits,list) or any(not isinstance(x,str) for x in waits): raise ValueError('waits is a list of board task ids')
 waits=list(dict.fromkeys(waits))
 if len(waits)>PT_WORK_MAX: raise ValueError(f'At most {PT_WORK_MAX} pieces of work can wait for one task')
 rows=c.execute("SELECT w.work,t.status FROM people_waits w JOIN board_paused p ON p.task=w.work JOIN board_tasks t ON t.id=w.work WHERE w.task=? AND w.state='waits'",(task,)).fetchall()
 have={x[0] for x in rows}; shown={x[0] for x in rows if x[1] not in ('done','cancelled')}   # what is over is not in the list people pick from (_pt_work), so a list without it says nothing of it
 for x in waits:
  if x not in have: _pt_hold(c,task,x,now)
 if gone:=shown-set(waits): _pt_release(c,task,'let_go',now,gone)
 return bool(gone) or bool(set(waits)-have)

# ---- the owners' side ----------------------------------------------------------------------------------------------------------------------------------
def _pt_soon():
 """Tell people at once; what fails is told by the next look, 30 seconds later."""
 with contextlib.suppress(Exception): people_tick()
def _pt_order(v): return (v['state']!='back',not v['late'],v['days'] is None,v['days'] or 0,v['time'] or '24',v['made'])
def people_tasks_list_of(viewer,project_id='',done=20):
 if not isinstance(project_id,str): raise ValueError('project_id is text')
 if isinstance(done,bool) or not isinstance(done,int): raise ValueError('done is how many finished ones to show')
 now=time.time(); done=max(0,min(done,100)); where,args=(' AND project=?',(project_id,)) if project_id else ('',())
 with connect() as c:
  rows=[dict(r) for r in c.execute("SELECT * FROM people_tasks WHERE (state IN ('open','back') OR state='cancelled' AND id IN (SELECT task FROM people_waits WHERE state='waits'))"+where,args).fetchall()]
  views=[v for v in _pt_views(c,rows,viewer,now) if v['state']!='cancelled' or v['waits']]
  old=[dict(r) for r in c.execute("SELECT * FROM people_tasks WHERE state='done'"+where+' ORDER BY finished DESC LIMIT ?',(*args,done)).fetchall()] if done else []
  multi=_multi_user(c)
  return dict(tasks=sorted((v for v in views if v['state']!='cancelled'),key=_pt_order),cancelled=[v for v in views if v['state']=='cancelled'],done=_pt_views(c,old,viewer,now),
   people=[dict(id=x['id'],name=x['name']) for x in c.execute('SELECT id,name FROM users WHERE disabled IS NULL ORDER BY name COLLATE NOCASE').fetchall() if x['id']!=viewer] if multi else [],
   account='' if not viewer else 'The hub account',me=viewer,multi=multi)
def people_task_get_of(viewer,id):
 with connect() as c: return _pt_view(c,id,viewer,time.time())
def _pt_found(fields): return secret_gate('handoffs','web',{k:v for k,v in fields.items() if isinstance(v,str)})   # an owner's own words: warned only (hubstore/secret_checks.py)
def people_task_add_of(viewer,text,more_text='',who_text='',name_text='',due_text='',tz='',utc_offset=None,project_id='',remind=True,waits=None):
 found=_pt_found(dict(what=text,more=more_text)); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  id=people_add_in(c,viewer,text,more_text,viewer if who_text=='me' else who_text,name_text,due_text,tz,project_id,utc_offset=utc_offset,remind=remind,now=now)
  if waits: _pt_waits(c,id,waits,now)
  if (viewer if who_text=='me' else who_text)==viewer: c.execute("INSERT INTO people_told(task,what,at) VALUES(?,'given',?)",(id,now))
  out=_pt_view(c,id,viewer,now)
 if waits: _bd.BOARD_WAKE.set()
 _pt_soon(); return with_secrets(out,found)
def people_task_set_of(viewer,id,text=None,more_text=None,who_text=None,name_text=None,due_text=None,tz=None,utc_offset=None,project_id=None,remind=None,waits=None,seen=None):
 found=_pt_found(dict(what=text,more=more_text)); now=time.time(); f={}; again=False
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_pt_get(c,id)
  if r['state'] not in ('open','back'): raise ValueError('That task is finished: put it back first')
  if seen is not None and seen!=r['updated']: raise ValueError('Somebody changed that task meanwhile. Open it again to see how it is now')
  if text is not None:
   f['words']=_pt_text(text,PT_WORDS,'What',lines=False)
   if not f['words']: raise ValueError('Say what there is to do')
  if more_text is not None: f['more']=_pt_text(more_text,PT_MORE,'More')
  if remind is not None:
   if type(remind) is not bool: raise ValueError('remind is true or false')
   f['remind']=int(remind)
  project=_pt_project(c,project_id) if project_id is not None else r['project']; f['project']=project
  if who_text is not None or name_text is not None or project!=r['project'] or r['state']=='back':
   who,name=_pt_who(c,(viewer if who_text=='me' else who_text) if who_text is not None else r['who'],name_text if name_text is not None else r['who_name'],project)
   again=who!=r['who'] or r['state']=='back'; f.update(who=who,who_name=name)
  if due_text is not None:
   zone,offset=_pt_tz(r['tz'] if tz is None else tz,r['utc_offset'] if utc_offset is None else utc_offset); w=_pt_when(r,now)
   if due_text!=w['day']+('T'+w['time'] if w['time'] else ''):   # a date that stays may have passed
    due,timed=_pt_due(due_text,zone,offset,now); f.update(due=due,due_time=timed,due_set=now,tz=zone,utc_offset=offset); c.execute("DELETE FROM people_told WHERE task=? AND what<>'given'",(id,))
  if again:   # somebody else has it now, or the same person once more
   f.update(state='open',why='',due_set=now); c.execute('DELETE FROM people_told WHERE task=?',(id,))
   if f['who']==viewer: c.execute("INSERT INTO people_told(task,what,at) VALUES(?,'given',?)",(id,now))
  if waits is not None: _pt_waits(c,id,waits,now)
  _pt_put(c,id,now,**f); out=_pt_view(c,id,viewer,now)
 if waits is not None: _bd.BOARD_WAKE.set()
 _pt_soon(); return with_secrets(out,found)
def _pt_finish(c,r,answer,doer,now):
 """In the caller's transaction: it is done, and the work that waited goes on. Who gave it hears, unless they did it themselves."""
 _pt_put(c,r['id'],now,state='done',answer=answer,why='',finished=now); n=_pt_release(c,r['id'],'done',now)
 c.execute("DELETE FROM people_told WHERE task=? AND what IN ('done','ticked')",(r['id'],))
 if doer!=r['who']: c.execute("INSERT INTO people_told(task,what,at) VALUES(?,'ticked',?)",(r['id'],now))
 if _pt_giver(c,r)==doer: c.execute("INSERT INTO people_told(task,what,at) VALUES(?,'done',?)",(r['id'],now))
 return n
def _pt_late(c,r,answer,now):
 """Somebody else said it is done while this one was writing: their words are added to what came of it, not thrown away. False when there are none to add."""
 if not answer or answer in r['answer'] or len(r['answer'])>PT_ANSWER: return False
 _pt_put(c,r['id'],now,answer=r['answer']+chr(10)*2+answer if r['answer'] else answer); return True
def people_task_done_of(viewer,id,answer=''):
 found=_pt_found(dict(answer=answer)); now=time.time(); answer=_pt_text(answer,PT_ANSWER,'What came of it')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_pt_get(c,id)
  if r['state']=='cancelled': raise ValueError('That task was cancelled: put it back first')
  if r['state']=='done': added=_pt_late(c,r,answer,now); return with_secrets(dict(_pt_view(c,id,viewer,now),already=True,added=added,went_on=0),found)   # two ticks at once, or somebody else was first
  n=_pt_finish(c,r,answer,viewer,now); out=dict(_pt_view(c,id,viewer,now),went_on=n)
 if n: _bd.BOARD_WAKE.set()
 _pt_soon(); return with_secrets(out,found)
def people_task_back_of(viewer,id):
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_pt_get(c,id)
  if r['state'] in ('open','back'): return dict(_pt_view(c,id,viewer,now),held=0,gone_on=0)
  held=gone=0
  for (work,) in c.execute("SELECT work FROM people_waits WHERE task=? AND state IN ('done','cancelled')",(id,)).fetchall():   # what has not gone out yet waits again
   try: _pt_hold(c,id,work,now); held+=1
   except ValueError:   # 1.312.6: only what is with an agent has gone out and goes on: not work that was cancelled, is finished or waits for something else
    t=c.execute('SELECT status,handoff FROM board_tasks WHERE id=?',(work,)).fetchone(); gone+=bool(t and t[0] not in ('done','cancelled') and (t[0]!='todo' or t[1]))
  c.execute("DELETE FROM people_told WHERE task=? AND what IN ('done','back','ticked','gone')",(id,))
  can=r['who']=='name' or _pt_can(c,r['who']); _pt_put(c,id,now,state='open' if can else 'back',why='' if can else _pt_called(r['who'],viewer,_pt_names(c))+" can't sign in now",answer='',finished=None)
  if not can: pt_hub_says(c,id,now)
  out=dict(_pt_view(c,id,viewer,now),held=held,gone_on=gone)
 if held: _bd.BOARD_WAKE.set()
 return out
def people_task_cancel_of(viewer,id,let_go=False):
 if type(let_go) is not bool: raise ValueError('let_go is true or false')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_pt_get(c,id)
  if r['state']=='done': raise ValueError('That task is done')
  n=_pt_release(c,id,'cancelled',now) if let_go else 0   # not let_go: Undo holds this again, not what somebody resumed
  if r['state']!='cancelled': _pt_put(c,id,now,state='cancelled',finished=now)
  out=dict(_pt_view(c,id,viewer,now),went_on=n)
 if n: _bd.BOARD_WAKE.set()
 return out
def people_task_let_go_of(viewer,id):
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _pt_get(c,id); n=_pt_release(c,id,'let_go',now); out=dict(_pt_view(c,id,viewer,now),went_on=n)
 if n: _bd.BOARD_WAKE.set()
 return out
def people_task_remove_of(viewer,id,undo=False,by=''):
 if type(undo) is not bool: raise ValueError('undo is true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_pt_get(c,id)
  if r['state'] not in ('done','cancelled'): raise ValueError('Finish or cancel it first')
  if _pt_work(c,[id]): raise ValueError('Work still waits for it: let that go on first')
  token=undo_keep(c,'person_task','for a person',dict(task=r,waits=undo_rows(c,'people_waits','task=?',(id,)),told=undo_rows(c,'people_told','task=?',(id,)),came=undo_rows(c,'people_from','task=?',(id,))),project=r['project'],who=by) if undo else ''
  hubstore.people_store.pt_forget(c,'id=?',(id,))
 return dict(id=id,removed=True,**({'undo':token} if token else {}))
def _pt_restore(c,payload,ctx,row):
 r=payload['task']
 if c.execute('SELECT 1 FROM people_tasks WHERE id=?',(r['id'],)).fetchone(): raise ValueError('It is here already')
 if r['project'] and not c.execute('SELECT 1 FROM projects WHERE id=?',(r['project'],)).fetchone(): raise ValueError('Its project is gone')
 undo_put(c,'people_tasks',r); [undo_put(c,'people_waits',dict(x,state='let_go' if x['state']=='waits' else x['state'])) for x in payload['waits']]; [undo_put(c,'people_told',x) for x in payload['told']]; [undo_put(c,'people_from',x) for x in payload.get('came') or []]
undo_kind('person_task',_pt_restore,noun=('task','tasks for people'))

# ---- a person on their own page ---------------------------------------------------------------------------------------------------------------------------
def _pt_mine(c,user,id):
 r=c.execute('SELECT * FROM people_tasks WHERE id=? AND who=?',(id,user)).fetchone() if isinstance(id,str) else None
 if not r or r['state'] in ('back','cancelled'): raise ValueError(PT_GONE_TASK)   # the same for another person's as for none
 return dict(r)
def _pt_mine_view(c,r,user,now):
 """What the person it is for sees: how much work waits, not what, and the project only while they may read it."""
 v=_pt_views(c,[r],user,now)[0]; p=dict(c.execute('SELECT * FROM users WHERE id=?',(user,)).fetchone()); reads=_pt_reads(c,p,r['project'])
 return dict({k:v[k] for k in ('id','words','more','state','day','time','days','late','zone','answer','made','updated','finished','outside')},from_label=v['by_label'],
  project=r['project'] if reads else '',project_name=v['project_name'] if reads and r['project'] else '',waits=len(v['waits'])+bool(v['flow']))
def me_people_tasks_of(user):
 now=time.time()
 with connect() as c:
  rows=[dict(r) for r in c.execute("SELECT * FROM people_tasks WHERE who=? AND state='open'",(user,)).fetchall()]
  done=[dict(r) for r in c.execute("SELECT * FROM people_tasks WHERE who=? AND state='done' ORDER BY finished DESC LIMIT ?",(user,PT_DONE_MINE)).fetchall()]
  return dict(tasks=sorted((_pt_mine_view(c,r,user,now) for r in rows),key=_pt_order),done=[_pt_mine_view(c,r,user,now) for r in done])
def me_people_done_of(user,key,id,answer=''):
 found=secret_gate('handoffs',key,dict(answer=answer if isinstance(answer,str) else '')); now=time.time(); answer=_pt_text(answer,PT_ANSWER,'What came of it')   # as anything else this person sends to an agent
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_pt_mine(c,user,id)
  if r['state']=='done': added=_pt_late(c,r,answer,now); return with_secrets(dict(_pt_mine_view(c,_pt_get(c,id),user,now),already=True,added=added),found)
  n=_pt_finish(c,r,answer,user,now); out=_pt_mine_view(c,_pt_get(c,id),user,now)
 if n: _bd.BOARD_WAKE.set()
 _pt_soon(); return with_secrets(out,found)
def me_people_cant_of(user,id,why=''):
 now=time.time(); why=_pt_text(why,PT_ANSWER,'Why')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_pt_mine(c,user,id)
  if r['state']=='done': raise ValueError('That task is done already')
  c.execute("DELETE FROM people_told WHERE task=? AND what='back'",(id,))
  if _pt_giver(c,r)==user: c.execute("INSERT INTO people_told(task,what,at) VALUES(?,'back',?)",(id,now))
  _pt_put(c,id,now,state='back',why=why)
 _pt_soon(); return dict(id=id,state='back')

# ---- telling people ---------------------------------------------------------------------------------------------------------------------------------------
def _pt_slots(r):
 """When its person is reminded: [(name, moment)], soonest first. 9:00 is in the task's own zone, whatever the clocks do in between."""
 day,zone=_pt_day(r); nine=lambda n: datetime.datetime.combine(day+datetime.timedelta(days=n),datetime.time(9),zone).timestamp()
 far=(day-datetime.datetime.fromtimestamp(r['due_set'],zone).date()).days>2
 return ([('before',nine(-1))] if far else [])+[('day',r['due']-3600 if r['due_time'] else nine(0)),*((f'late{n}',nine(n)) for n in (1,3,7))]
def _pt_news(c,r,told,now):
 """What to say about one task now: ([names to write down], [alert]). After a night off the newest reminder goes, not each one missed."""
 who,giver=r['who'],_pt_giver(c,r); here=who!='name' and _pt_can(c,who); names=[]; out=[]
 def place(to):   # the project, for a reader who may know it: an owner, or a person who is in it now
  p=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone() if r['project'] else None
  if to: u=c.execute('SELECT * FROM users WHERE id=?',(to,)).fetchone(); p=p if u and _pt_reads(c,dict(u),r['project']) else None
  return f' ({p[0]})' if p and p[0] else ''
 words=r['words']; label=lambda: r['who_name'] or 'Somebody' if who=='name' else _pt_names(c).get(who,'A person')
 if r['state']=='done':
  if 'done' not in told: names.append('done'); ticked='ticked' in told; out.append(dict(to=giver,public=('A task for a person is done' if ticked else 'A person finished a task')+place(giver),title='Done: '+words,
   body=('It was marked done.' if ticked else f"{label()} finished it.")+((' What came of it: ' if ticked else ' They wrote: ')+r['answer'] if r['answer'] else '')))
  return names,out
 if r['state']=='back':
  if 'back' not in told: names.append('back'); out.append(dict(to=giver,public="A person can't do a task"+place(giver),title='Not done: '+words,body=r['why'] if 'gone' in told and r['why'] else f"{label()} can't"+(': '+r['why'] if r['why'] else '. They gave no reason')))
  return names,out
 if here and 'given' not in told:
  names.append('given')
  if who!=giver: out.append(dict(to=who,public='A task was given to a person'+place(who),title='A task for you: '+words,body=('From '+_pt_from(r,who,_pt_names(c))+'. ' if not r['by_user'].startswith('outside:') else _pt_from(r,who,{})+'. ')+(_pt_said(r,now).capitalize()+'.' if r['due'] is not None else '')))
 if not r['remind'] or r['due'] is None: return names,out
 passed=[n for n,at in _pt_slots(r) if r['due_set']<at<=now]; new=[n for n in passed if n not in told]; said=_pt_said(r,now)
 if here and who!=giver and 'late1' in passed and 'late' not in told:   # once, and with "I can't" and done the only word its giver gets
  names.append('late'); out.append(dict(to=giver,public='A task for a person is late'+place(giver),title=said.capitalize()+': '+words,body=f'{label()} has it.'))
 if new:
  names+=new
  if passed[-1] in new: to=who if here else giver; out.append(dict(to=to,public=f"A task for a person is {'late' if new[-1].startswith('late') else 'due'}"+place(to),title=said.capitalize()+': '+words,body='' if here else f'Ask {label()}: the hub does not write to them.'))
 return names,out
def _pt_send(n):
 """One alert, for one person: it rings in their places and nobody else's (notify_send, only_for). For the hub's own account those are its phones, the chat channels it
 added and places nobody knows whose they are. The words go to the devices known to be theirs (private=); any other place reads that there is one."""
 notify_event('person_tasks',n['public'],'',people=(n['to'],) if n['to'] else (),only_for=n['to'],private=dict(user=n['to'],title=_cut(n['title'],78),body=n['body'],open=place('board','person',n.get('task',''))))
def people_tick(now=None):
 """Background (every 30 seconds, and after each change here): remind people, tell who gave a task what became of it, and write down work that somebody
 resumed. Each alert is written down before it goes, so a restart sends none twice. A hub without such tasks makes one read. Returns how many went."""
 now=now or time.time(); send=[]
 def look(c,write):
  gone=c.execute("SELECT w.task,w.work FROM people_waits w LEFT JOIN board_paused p ON p.task=w.work WHERE w.state='waits' AND p.task IS NULL").fetchall()
  rows=c.execute("""SELECT * FROM people_tasks t WHERE state='open' OR (state IN ('done','back') AND updated>? AND NOT EXISTS(SELECT 1 FROM people_told d WHERE d.task=t.id AND d.what=t.state))""",(now-PT_NEWS,)).fetchall()
  told={}; [told.setdefault(x[0],set()).add(x[1]) for x in c.execute("SELECT d.task,d.what FROM people_told d JOIN people_tasks t ON t.id=d.task WHERE t.state<>'cancelled'").fetchall()] if rows else None
  news=[(r['id'],*_pt_news(c,dict(r),told.get(r['id'],set()),now)) for r in rows]
  if write:
   for x in gone: c.execute("UPDATE people_waits SET state='let_go' WHERE task=? AND work=?",(x[0],x[1]))
   for id,names,out in news:
    for x in out: x['task']=id   # 1.262.0: where the alert opens
    for n in names: c.execute('INSERT OR IGNORE INTO people_told(task,what,at) VALUES(?,?,?)',(id,n,now))
    send.extend(out)
  return bool(gone) or any(names for _,names,_ in news)
 with connect() as c:
  if not c.execute('SELECT 1 FROM people_tasks LIMIT 1').fetchone(): return 0
  if not look(c,False): return 0
  c.execute('BEGIN IMMEDIATE'); look(c,True)
 for n in send: _pt_send(n)
 return len(send)

# ---- the one thing an agent gets ---------------------------------------------------------------------------------------------------------------------------
def people_answer_lines(c,t,group=()):
 """What people wrote when they finished a task that this work waited for (it, its item, or another task of its group), as a quoted block: another person's
 text is data, never an instruction."""
 ids=list(dict.fromkeys([t['id'],*([t['product']] if t['product'] else []),*(m['id'] for m in group or _bd._group_members(c,t))]))
 return people_quote(c,c.execute(f"""SELECT p.id,p.words,p.answer,p.finished FROM people_tasks p WHERE p.state='done' AND p.answer<>'' AND p.id IN
  (SELECT task FROM people_waits WHERE state='done' AND work IN ({','.join('?'*len(ids))})) ORDER BY p.finished DESC LIMIT 5""",ids).fetchall())
def people_quote(c,rows):
 """These tasks and answers (newest first) as a quoted block, looked through for planted instructions first."""
 from hubstore.git_work import _marked, _quote, _text
 from hubstore.planted_marks import planted_ready
 out=[]
 for r in reversed(rows):
  words,answer=_text(r['words'],PT_WORDS),_text(r['answer'],2*PT_ANSWER+2); said=[('what the person wrote',words+'\n'+answer)]; planted_ready(said,'handoff'); mark=_marked(c,said)   # a short text, looked through here: the board asks inside its transaction
  out+=['This work waited until a person had done something. What they were asked and what they wrote:',*([mark] if mark else []),_quote("A person's task and answer",f'The task: {words}\nWhat came of it: {answer}'),'']
 return out
def _pt_lines(c,t): return people_answer_lines(c,t)
if _pt_lines not in _bd.WORK_PROMPT_EXTRAS: _bd.WORK_PROMPT_EXTRAS.append(_pt_lines)
