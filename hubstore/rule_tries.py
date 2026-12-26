"""Try a rule before you turn it on, and why it did or did not run (hub 1.242.0; docs/event-rules.md, "Try it over the past" and "Why").

- event_rule_history walks an event rule (hubstore/event_rules.py), saved or still being written, over what the hub has on record of the last days,
  newest 200 at most: when it would have run, held back by its own pause or cap, or left alone because a rule or flow made it happen, and the
  exact item or alert. It reads only. How far back it could look is part of the answer: records go (a board task is deleted, saves are pruned,
  a routine keeps 50 runs), and who or what was paused back then is not on record, so that is not counted.
- event_rule_decisions lists what a rule that is on decided, newest first: its runs and what it held back (event_rule_runs, as before), and what it
  looked at that did not meet its condition (rule_misses): a save whose files do not match, checks that passed, a deploy that went live.
Own table; plain SQL (SQLite and PostgreSQL)."""
import time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import HELD_PROJECTS

RT_BACK=(1,60,14); RT_ROWS=50; RT_KEEP=100; RT_KEEP_DAYS=14; RT_LIMIT=200
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS rule_misses(id INTEGER PRIMARY KEY AUTOINCREMENT,rule TEXT NOT NULL,project TEXT NOT NULL,event TEXT NOT NULL,at REAL NOT NULL,
  what TEXT NOT NULL DEFAULT '',why TEXT NOT NULL DEFAULT '',UNIQUE(rule,event));
 ''')

# ---- what a rule looked at and left, because it did not meet its condition ----------------------------------------------------------------------
def rule_missed(c,rule,event): return c.execute('SELECT 1 FROM rule_misses WHERE rule=? AND event=?',(rule,event)).fetchone() is not None
def rule_misses_note(c,r,found,lo,now):
 """One look's misses of rule r: found (saves that do not match, from event_rules._events), and what ended well where the rule waits for a fault.
 Each is written once. A read when there is nothing new."""
 from hubstore import event_rules as er
 pid,t=r['project'],r['trigger']; lo=max(lo,r['since']); found=[x for x in found if x[1]>=r['since']]
 if t=='deploy_failed':
  from hubstore.deploys import DEPLOY_ACTIONS
  for x in c.execute(f"SELECT id,target,revision,finished FROM tasks WHERE project=? AND status='done' AND finished>=? AND (kind='sync' OR (kind='run' AND name IN ({','.join('?'*len(DEPLOY_ACTIONS))})))",(pid,lo,*DEPLOY_ACTIONS)).fetchall():
   found.append((f"deploy:{x['id']}:{int(x['finished'])}",x['finished'],(f"The deploy of revision {x['revision']}" if x['revision'] else 'A deploy')+' on '+er._clean(er._label(c,x['target']),80),'It did not fail'))
 elif t=='check_failed':
  for x in c.execute("SELECT revision,state,finished FROM live_check_runs WHERE project=? AND state<>'failed' AND finished>=?",(pid,lo)).fetchall():
   found.append((f"check:{x['revision']}:{int(x['finished'])}",x['finished'],f"The checks before going live of revision {x['revision']}",'None failed'))
 elif t=='done':
  for x in c.execute("SELECT id,title,COALESCE(finished,updated) AS at FROM board_tasks WHERE project=? AND status='done' AND product<>'' AND COALESCE(finished,updated)>=? ORDER BY 3 DESC LIMIT 50",(pid,lo)).fetchall():
   found.append((f"done:{x['id']}:{int(x['at'])}",x['at'],f"{er._q(er._clean(x['title'],100),100)} finished on the board",'It is one task inside an item: this rule waits for the whole item'))
 elif t=='routine_failed':
  w,a=('rr.routine=?',(er._params(r)['watch'],)) if er._params(r).get('watch') else ('rr.routine IN (SELECT routine FROM recipes WHERE project=?)',(pid,))
  for x in c.execute("SELECT rr.id,t.name,h.finished FROM routine_runs rr JOIN routines t ON t.id=rr.routine JOIN prompt_handoffs h ON h.id=rr.handoff WHERE "+w+" AND rr.outcome='sent' AND h.status='answered' AND h.finished>=?",(*a,lo)).fetchall():
   found.append((f"routine:{x['id']}",x['finished'],f"The routine {er._q(er._clean(x['name'],100),100)} ended",'It did not fail'))
 new=[x for x in found if not rule_missed(c,r['id'],x[0])]
 if not new: return 0
 c.execute('BEGIN IMMEDIATE')
 for key,at,what,why in new: c.execute('INSERT INTO rule_misses(rule,project,event,at,what,why) VALUES(?,?,?,?,?,?) ON CONFLICT(rule,event) DO NOTHING',(r['id'],pid,key,at,_cut(what,300),_cut(why,400)))
 return len(new)
def rule_misses_tidy(c,now):
 c.execute(f"DELETE FROM rule_misses WHERE project NOT IN {HELD_PROJECTS} AND at<? AND (at<? OR rule NOT IN (SELECT id FROM event_rules) OR id<=COALESCE((SELECT x.id FROM rule_misses x WHERE x.rule=rule_misses.rule ORDER BY x.id DESC LIMIT 1 OFFSET ?),0))",
  (now-3600,now-RT_KEEP_DAYS*86400,RT_KEEP))

# ---- over the past ------------------------------------------------------------------------------------------------------------------------------
def _rt_quiet(c,r,lo,now,made):
 """The quiet times that would have counted: a save no rule had a part in, then nothing for the rule's days."""
 from hubstore import event_rules as er
 days=er._params(r).get('days') or er.ER_DAYS[2]; name=er.project(c,r['project'])['name']; out=[]; after=None   # after: the save that ended the quiet time, going back
 for x in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT 400',(r['project'],)).fetchall():
  if er._er_recipes._hub_own(_rt_json(x['metadata'])) or er._made_revision(c,r['project'],x['revision'],made): continue
  at=x['created']+days*86400
  if at<=(after or now) and at>=lo: out.append(dict(key=f"quiet:{x['revision']}",at=at,own=False,project=name,revision=x['revision'],what=f"Nothing was saved for {days} day{'' if days==1 else 's'} after revision {x['revision']}"))
  after=x['created']
  if x['created']<lo-days*86400: break
 return sorted(out,key=lambda e:e['at'])
def _rt_json(t):
 import json
 try: v=json.loads(t)
 except (TypeError,ValueError): v={}
 return v if isinstance(v,dict) else {}
def _rt_needs(c,r,lo,made):
 """Each time a task went to Needs you, from the board's own history (a task may have gone on since)."""
 from hubstore import event_rules as er
 name=er.project(c,r['project'])['name']; out=[]
 for e in c.execute("SELECT e.id,e.at,e.text,t.id AS task,t.title FROM board_events e JOIN board_tasks t ON t.id=e.task WHERE t.project=? AND e.at>=? AND substr(e.text,1,10)='Needs you:' ORDER BY e.id DESC LIMIT ?",(r['project'],lo,RT_LIMIT)).fetchall():
  out.append(dict(key=f"needs:{e['task']}:{e['id']}",at=e['at'],own=e['task'] in made['tasks'],project=name,what=f"The board task {er._q(er._clean(e['title'],100),100)} needs a person",task=e['title'],error=e['text'][10:].strip()))
 return sorted(out,key=lambda e:e['at'])
def _rt_oldest(c,r):
 """The oldest record of this rule's kind that the hub still has for the project, or None."""
 from hubstore import event_rules as er
 pid,t=r['project'],r['trigger']; w=er._params(r).get('watch')
 q=dict(deploy_failed=("SELECT min(finished) FROM tasks WHERE project=? AND kind IN ('sync','run')",(pid,)),needs_you=('SELECT min(e.at) FROM board_events e JOIN board_tasks t ON t.id=e.task WHERE t.project=?',(pid,)),
  done=('SELECT min(created) FROM board_tasks WHERE project=?',(pid,)),person_done=('SELECT min(made) FROM people_tasks WHERE project=?',(pid,)),person_late=('SELECT min(made) FROM people_tasks WHERE project=?',(pid,)),check_failed=('SELECT min(finished) FROM live_check_runs WHERE project=?',(pid,)),
  routine_failed=('SELECT min(at) FROM routine_runs WHERE '+('routine=?' if w else 'routine IN (SELECT routine FROM recipes WHERE project=?)'),(w or pid,))).get(t,('SELECT min(created) FROM checkpoints WHERE project=?',(pid,)))
 return c.execute(*q).fetchone()[0]
def _rt_walk(c,r,back,now):
 from hubstore import event_rules as er
 lo=now-back*86400; made=er._made_for(c,now,r['action'],31+back); looked=lo; t=r['trigger']
 evs=_rt_needs(c,r,lo,made) if t=='needs_you' else _rt_quiet(c,r,lo,now,made) if t=='quiet' else er._events(c,r,lo,0,now,made,RT_LIMIT)
 if t=='saved':
  x=c.execute('SELECT created FROM checkpoints WHERE project=? AND created>=? ORDER BY revision DESC LIMIT 1 OFFSET ?',(r['project'],lo,RT_LIMIT-1)).fetchone()
  if x: looked=x[0]
 elif len(evs)>=RT_LIMIT: looked=evs[0]['at']
 oldest=_rt_oldest(c,r); p=er._params(r); ran=[]; rows=[]
 for ev in evs:
  why=''; state='done'
  if ev['own']: state,why='ignored','A rule made this happen, so no rule runs on it' if r['action']!='flow' else 'A flow or a rule made this happen, so it starts no flow'
  elif ran and ev['at']-ran[-1]<r['cooldown']*60: state,why='skipped',f"It would have run less than {r['cooldown']} minute{'' if r['cooldown']==1 else 's'} before (its cool-down)"
  elif sum(a>ev['at']-86400 for a in ran)>=r['max_day']: state,why='skipped',f"It would already have run {r['max_day']} time{'' if r['max_day']==1 else 's'} in 24 hours (its cap)"
  else: ran.append(ev['at'])
  x=dict(at=ev['at'],what=er._clean(ev['what'],300),state='would' if state=='done' else state,why=why,title='',text='')
  if state=='done' and r['action']=='board': x['title'],text=er._board_item(p,ev); x['text']=_cut(text,2000)
  elif state=='done' and r['action']=='person': x['title'],x['text']=er._person_item(p,ev)   # 1.276.0
  elif state=='done' and r['action']=='alert': x['title'],x['text']=er._alert_text(r,p,ev)
  rows.append(x)
 return dict(sentence=er._sentence(c,r),then=r['action'],back=back,looked_from=looked,held_from=oldest,cut=looked>lo,runs=len(ran),left=len(rows)-len(ran),
  rows=list(reversed(rows))[:RT_ROWS],more=max(0,len(rows)-RT_ROWS))
def _rt_history(project_id,user,id,back,given):
 from hubstore import event_rules as er
 back=er._whole(back,'back (days)',*RT_BACK); now=time.time()
 with connect() as c:
  er.project(c,project_id); r=dict(er._get(c,project_id,id)) if id else None
  if given.get('when'):
   import json
   keys=('when','then','paths','watch','days','title','text','routine','priority','flow')
   p=er._cleaned(c,project_id,user,*(given.get(k) for k in keys[:3]),given.get('watch') or '',given.get('days'),given.get('title') or '',given.get('text') if given.get('text') is not None else '',given.get('routine') or '',given.get('priority'),given.get('flow') or '',need=False,person=given.get('person'))   # 1.258.1: when it would have run does not hang on the text
   r=dict(id=id or '',project=project_id,trigger=given['when'],action=given['then'],params=json.dumps(p),cooldown=er._whole(given.get('cooldown'),'cooldown (minutes)',*er.ER_COOLDOWN),max_day=er._whole(given.get('max_day'),'max_day',*er.ER_DAY),since=0)
  elif not r: raise ValueError('Name a rule, or give its when and then')
  return _rt_walk(c,r,back,now)
def _rt_decisions(project_id,id,limit):
 from hubstore import event_rules as er
 if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=200: raise ValueError('limit is 1 to 200')
 now=time.time()
 with connect() as c:
  r=er._get(c,project_id,id); why=er._why_now(c,r,now)
  rows=[dict(at=x['at'],what=x['what'],state=x['state'],detail=x['detail']) for x in c.execute('SELECT * FROM event_rule_runs WHERE rule=? ORDER BY id DESC LIMIT ?',(id,limit)).fetchall()]
  rows+=[dict(at=x['at'],what=x['what'],state='nomatch',detail=x['why']) for x in c.execute('SELECT * FROM rule_misses WHERE rule=? ORDER BY at DESC LIMIT ?',(id,limit)).fetchall()]
  quiet=None
  if r['trigger']=='quiet':
   last=c.execute('SELECT max(created) FROM checkpoints WHERE project=?',(project_id,)).fetchone()[0]; quiet=dict(last=last,due=max(last or 0,r['since'])+(er._params(r).get('days') or er.ER_DAYS[2])*86400 if last else None)
  return dict(id=id,sentence=er._sentence(c,r),looked=r['looked'],since=r['since'],now=why,quiet=quiet,rows=sorted(rows,key=lambda x:-x['at'])[:limit],kept_days=er.ER_KEEP_DAYS,misses_days=RT_KEEP_DAYS)

def event_rule_history(project_id: str,id: str='',back: int | None=None,when: str='',then: str='',paths: list | None=None,watch: str='',days: int | None=None,title: str='',text: str='',
 routine: str='',priority: int | None=None,cooldown: int | None=None,max_day: int | None=None,flow: str='',person: dict | None=None):
 """Admin (portal): when an event rule would have run over the last `back` days (14, up to 60) and what it would have done, from what the hub still
 has on record: a saved rule (id), or one still being written (when, then and the rest, as event_rule_save takes them). Says how far back it
 could look. Starts, sends and records nothing."""
 return _rt_history(project_id,'',id,back,dict(when=when,then=then,paths=paths,watch=watch,days=days,title=title,text=text,routine=routine,priority=priority,cooldown=cooldown,max_day=max_day,flow=flow,person=person))
def event_rule_decisions(project_id: str,id: str,limit: int=50):
 """Admin (portal): what an event rule decided lately, newest first: each time it ran, was held back and why, and what it looked at that did not meet
 its condition; when it last looked, and why it would not run now, if so."""
 return _rt_decisions(project_id,id,limit)
def me_event_rule_history_of(key,project_id,id='',back=None,**given):
 from hubstore.event_rules import _me_named
 d=_rt_history(project_id,_me_named(key,project_id)[0],id,back,given); return dict(d,rows=[dict(x,title='',text='') for x in d['rows']]) if d['then']=='person' else d
def me_event_rule_decisions_of(key,project_id,id,limit=50):
 from hubstore.event_rules import _me_named
 _me_named(key,project_id); return _rt_decisions(project_id,id,limit)
