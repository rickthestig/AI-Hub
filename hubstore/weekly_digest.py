"""Weekly digest of agent work (hub 1.114.0; docs/weekly-digest.md): once a week, at the owner's day and time, the hub sums up what every
agent did across the hub's projects in the last seven days, what looks stuck and what waits on the owner, and sends a short summary to the
owner's alert destinations. The whole digest is on the Status page (Weekly digest), with the digests before it.

Where it comes from (read-only; nothing here changes the board, a hand-off or an approval):
- saves:     checkpoints made in the week, per project and per agent (the key's name each save carries, hubstore/revisions.py)
- board:     tasks added, done, cancelled and failed in the week, who did them (board labels, as hubstore/plugin_data.py names them), items done
- agents:    the finished reports agents sent with agent_status 'stopped' (agent_results), per agent and computer
- hand-offs: project hand-offs and quick tasks sent in the week, by state; approvals decided in the week
- stuck:     board tasks in Underway or Review not moved for WD_STUCK_HOURS (paused ones left out), quick tasks and hand-offs still open after
             WD_OPEN_HOURS, open clashes
- needs you: board tasks in Needs you (with the reason), approvals waiting, agents asking a question now
Text an agent wrote passes through redact() and is cut. The alert carries counts only (notify_send NT_BODY_MAX); its event is 'weekly',
which reaches every alert destination made before 1.114.0 once (meta notify_weekly); a destination can untick it. It is off until the owner
turns it on. The 'weekly' webhook category gets digest.weekly (counts only, no project, no titles).
Settings (meta weekly_digest): on, weekday (0 Monday to 6 Sunday), hour, minute, tz (an IANA name; utc_offset is the browser's, used where
the hub has no time zone data), send_empty (also send a week with nothing in it), last. Turning it on or changing the day or time starts from
the next time, never a past one. A week whose time passed while the hub was down is sent once when it is back.
Owner only (every project, every agent); a person's own digest on a hub for more than one person is not built.
New table only: weekly_digest_log; plain SQL for SQLite and PostgreSQL."""
import datetime, json, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.identity import hub_name
from hubstore.notify_send import notify_event
from hubstore.redact import redact
from hubstore.routines import _zone
from hubstore.webhooks import _wh_wanted

WD_WEEKDAYS=('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')
WD_DEFAULT=dict(on=False,weekday=0,hour=9,minute=0,tz='UTC',utc_offset=None,send_empty=False,last=0.0)
WD_DAYS=7                     # the digest covers the seven days before its time
WD_STUCK_HOURS=48             # a board task in Underway or Review not moved for this long looks stuck
WD_OPEN_HOURS=24              # a quick task or hand-off still open after this long looks stuck
WD_LIST=8                     # rows a list in the digest shows (its count is always whole)
WD_ROWS=5000                  # rows read from one table for one week
WD_TEXT=240                   # characters of one reason or failure
WD_LOG_DAYS=400; WD_LOG_MAX=200   # digests kept
WD_RECENT=12                  # digests listed
WD_TZ_MAX=64

with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS weekly_digest_log(id INTEGER PRIMARY KEY,at REAL NOT NULL,period_start REAL NOT NULL,period_end REAL NOT NULL,
  title TEXT NOT NULL,body TEXT NOT NULL,data TEXT NOT NULL DEFAULT '{}',sent INTEGER NOT NULL DEFAULT 0,manual INTEGER NOT NULL DEFAULT 0)''')
 c.execute('CREATE INDEX IF NOT EXISTS weekly_digest_log_at ON weekly_digest_log(at)')
 c.execute('BEGIN IMMEDIATE')
 # Once: the 'weekly' alert reaches every alert destination made before it (as memory_check.py did for 'memories'). The digest is off until
 # the owner turns it on, so nobody gets it before then.
 if not c.execute("SELECT 1 FROM meta WHERE key='notify_weekly'").fetchone():
  for r in c.execute('SELECT id,events FROM notify_targets').fetchall():
   try: had=json.loads(r['events'])
   except ValueError: continue
   if isinstance(had,list) and 'weekly' not in had: c.execute('UPDATE notify_targets SET events=? WHERE id=?',(json.dumps(had+['weekly']),r['id']))
  c.execute("INSERT INTO meta(key,value) VALUES('notify_weekly',?)",(json.dumps(['weekly']),))
 c.execute('COMMIT')

# ---- settings ----------------------------------------------------------------------------------------------------------------------------
def _wd_conf(c):
 r=c.execute("SELECT value FROM meta WHERE key='weekly_digest'").fetchone()
 conf=dict(WD_DEFAULT)
 if r:
  try: saved=json.loads(r[0])
  except ValueError: saved={}
  if isinstance(saved,dict): conf.update({k:saved[k] for k in WD_DEFAULT if k in saved})
 return conf
def _wd_conf_set(c,conf):
 c.execute("INSERT INTO meta(key,value) VALUES('weekly_digest',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(conf,sort_keys=True),))
def _whole(v,name,low,high):
 if isinstance(v,bool) or not isinstance(v,int) or not low<=v<=high: raise ValueError(f'{name} must be a whole number from {low} to {high}')
 return v
def _flag(v,name):
 if not isinstance(v,bool): raise ValueError(f'{name} must be true or false')
 return v
def _wd_zone(conf): return _zone(conf.get('tz') or 'UTC',conf.get('utc_offset'))
def _slot(conf,zone,day):
 return datetime.datetime(day.year,day.month,day.day,int(conf['hour']),int(conf['minute']),tzinfo=zone).timestamp()
def _wd_due(conf,now):
 """The latest weekly time at or before now (a Unix time), in the digest's own zone."""
 zone=_wd_zone(conf)[0]; today=datetime.datetime.fromtimestamp(now,zone).date()
 for k in range(15):
  day=today-datetime.timedelta(days=k)
  if day.weekday()==int(conf['weekday']):
   due=_slot(conf,zone,day)
   if due<=now: return due
 return None
def _wd_next(conf,now):
 zone=_wd_zone(conf)[0]; today=datetime.datetime.fromtimestamp(now,zone).date()
 for k in range(15):
  day=today+datetime.timedelta(days=k)
  if day.weekday()==int(conf['weekday']):
   due=_slot(conf,zone,day)
   if due>now: return due
 return None
def _wd_when(conf):
 return f"{WD_WEEKDAYS[int(conf['weekday'])]}s at {int(conf['hour']):02d}:{int(conf['minute']):02d} ({_wd_zone(conf)[1]})"
def weekly_digest_settings():
 """Admin (portal), owner: the weekly digest's settings (on, weekday 0 Monday to 6 Sunday, hour, minute, tz, send_empty), when it is sent
 next, its schedule in words and the latest digest's summary."""
 now=time.time()
 with connect() as c:
  conf=_wd_conf(c)
  out={k:conf[k] for k in ('on','weekday','hour','minute','tz','utc_offset','send_empty')}
  out.update(when=_wd_when(conf),next=_wd_next(conf,now) if conf['on'] else None,weekdays=list(WD_WEEKDAYS),zone_note=_wd_zone(conf)[2],
   days=WD_DAYS,stuck_hours=WD_STUCK_HOURS,open_hours=WD_OPEN_HOURS)
  r=c.execute('SELECT * FROM weekly_digest_log ORDER BY at DESC,id DESC LIMIT 1').fetchone()
  out['latest']=_wd_row(r) if r else None
 return out
def weekly_digest_settings_set(on: bool | None=None,weekday: int | None=None,hour: int | None=None,minute: int | None=None,tz: str | None=None,
                               utc_offset: int | None=None,send_empty: bool | None=None):
 """Admin (portal), owner: change the weekly digest. on: send it every week. weekday 0 (Monday) to 6 (Sunday), hour 0-23, minute 0-59,
 tz: an IANA time zone name such as America/Chicago (utc_offset, minutes east of UTC, is used where the hub has no time zone data).
 send_empty: also send a week in which nothing happened. Turning it on or changing the day or time starts from the next time, never a past one."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  conf=_wd_conf(c); was=(conf['on'],conf['weekday'],conf['hour'],conf['minute'],conf['tz'],conf['utc_offset'])
  if on is not None: conf['on']=_flag(on,'on')
  if weekday is not None: conf['weekday']=_whole(weekday,'weekday',0,6)
  if hour is not None: conf['hour']=_whole(hour,'hour',0,23)
  if minute is not None: conf['minute']=_whole(minute,'minute',0,59)
  if tz is not None:
   if not isinstance(tz,str) or not tz.strip() or len(tz)>WD_TZ_MAX or not all(ch.isalnum() or ch in '_+-/' for ch in tz.strip()):
    raise ValueError('tz must be a time zone name such as Europe/Berlin or America/New_York, or UTC')
   conf['tz']=tz.strip()
  if utc_offset is not None: conf['utc_offset']=_whole(utc_offset,'utc_offset',-840,840)
  if send_empty is not None: conf['send_empty']=_flag(send_empty,'send_empty')
  if (conf['on'],conf['weekday'],conf['hour'],conf['minute'],conf['tz'],conf['utc_offset'])!=was: conf['last']=time.time()   # never a past week's time
  _wd_conf_set(c,conf)
  c.execute('COMMIT')
 return weekly_digest_settings()

# ---- building one digest -----------------------------------------------------------------------------------------------------------------
def _text(v,most=WD_TEXT): return _cut(redact(v or ''),most)
def _top(counts,most=WD_LIST):
 """[{who, count}] most first, then by name."""
 return [dict(who=k,count=n) for k,n in sorted(counts.items(),key=lambda x:(-x[1],x[0]))[:most]]
def _bump(d,k,n=1): d[k]=d.get(k,0)+n
def _names(c): return {r[0]:r[1] for r in c.execute('SELECT id,name FROM projects')}
def _saves(c,start,end,names):
 rows=c.execute('SELECT project,revision,created,metadata FROM checkpoints WHERE created>=? AND created<? ORDER BY created LIMIT ?',(start,end,WD_ROWS)).fetchall()
 per={}; by={}
 for r in rows:
  try: meta=json.loads(r['metadata'] or '{}')
  except ValueError: meta={}
  who=str(meta.get('auth') or '') if isinstance(meta,dict) else ''
  who={'':'the hub','local':'the hub','web':'the portal'}.get(who,who)
  p=per.setdefault(r['project'],dict(id=r['project'],name=names.get(r['project'],r['project']),saves=0,first=r['revision'],last=r['revision']))
  p['saves']+=1; p['first']=min(p['first'],r['revision']); p['last']=max(p['last'],r['revision'])
  _bump(by,_cut(who,120))
 projects=sorted(per.values(),key=lambda p:(-p['saves'],p['name']))
 return dict(total=len(rows),projects=len(projects),by_project=projects[:WD_LIST],by_agent=_top(by),agents=len(by),capped=len(rows)>=WD_ROWS)
def _task_row(c,r,names,cache):
 from hubstore.plugin_data import _pd_labels
 try: who,rev=_pd_labels(c,r,cache)
 except Exception: who,rev='',''
 return dict(id=r['id'],title=_cut(r['title'] or '',160),project=r['project'] or '',project_name=names.get(r['project'] or '',''),status=r['status'],
  assignee=who,reviewer=rev,updated=r['updated'])
def _board(c,start,end,names,cache):
 out=dict(added=0,done=0,cancelled=0,failed=0,items_done=[],done_by=[],failures=[])
 try:
  out['added']=c.execute("SELECT count(*) FROM board_tasks WHERE kind!='product' AND created>=? AND created<?",(start,end)).fetchone()[0]
  by={}
  for r in c.execute("SELECT * FROM board_tasks WHERE status IN ('done','cancelled') AND finished>=? AND finished<? ORDER BY finished LIMIT ?",(start,end,WD_ROWS)).fetchall():
   if r['kind']=='product':
    if r['status']=='done' and len(out['items_done'])<WD_LIST: out['items_done'].append(_task_row(c,r,names,cache))
    continue
   out[r['status']]+=1
   if r['status']=='done': _bump(by,_task_row(c,r,names,cache)['assignee'] or 'no agent named')
  out['done_by']=_top(by)
  fails=c.execute('SELECT f.at,f.who,f.text,t.* FROM board_failures f JOIN board_tasks t ON t.id=f.task WHERE f.at>=? AND f.at<? ORDER BY f.at DESC LIMIT ?',(start,end,WD_ROWS)).fetchall()
  out['failed']=len(fails)
  out['failures']=[dict(_task_row(c,r,names,cache),at=r['at'],why=_text(r['text'])) for r in fails[:WD_LIST]]
 except Exception as e:
  if 'board_' not in str(e): raise
 return out
def _agents(start,end):
 from hubstore.agent_status import agent_results_list
 by={}; n=0
 for x in agent_results_list(200):
  if not start<=x['at']<end: continue
  n+=1; _bump(by,f"{x['agent']} on {x['computer_name'] or x['client_label'] or 'a computer'}")
 return dict(reports=n,by_agent=_top(by),agents=len(by))
def _handoffs(c,start,end,now):
 quick={}; projects={}
 for r in c.execute('SELECT status FROM prompt_handoffs WHERE created>=? AND created<? LIMIT ?',(start,end,WD_ROWS)).fetchall(): _bump(quick,r['status'])
 for r in c.execute('SELECT status FROM handoffs WHERE created>=? AND created<? LIMIT ?',(start,end,WD_ROWS)).fetchall(): _bump(projects,r['status'])
 old=now-WD_OPEN_HOURS*3600
 quick_open=c.execute("SELECT count(*) FROM prompt_handoffs WHERE status IN ('pending','claimed') AND created<?",(old,)).fetchone()[0]
 projects_open=c.execute("SELECT count(*) FROM handoffs WHERE status='pending' AND created<?",(old,)).fetchone()[0]
 return dict(quick=dict(sent=sum(quick.values()),by_state=quick),projects=dict(sent=sum(projects.values()),by_state=projects)),quick_open,projects_open
def _decided(c,start,end):
 out={}
 for r in c.execute('SELECT decision FROM approval_decisions WHERE at>=? AND at<? LIMIT ?',(start,end,WD_ROWS)).fetchall(): _bump(out,r['decision'])
 return out
def _stuck(c,now,names,cache,quick_open,projects_open):
 old=now-WD_STUCK_HOURS*3600; tasks=[]; n=0
 try:
  rows=c.execute("""SELECT * FROM board_tasks WHERE status IN ('underway','review') AND kind!='product' AND updated<?
   AND id NOT IN (SELECT task FROM board_paused) ORDER BY updated LIMIT ?""",(old,WD_ROWS)).fetchall()
  n=len(rows); tasks=[_task_row(c,r,names,cache) for r in rows[:WD_LIST]]
 except Exception as e:
  if 'board_' not in str(e): raise
 try: clashes=c.execute("SELECT count(*) FROM clashes WHERE state='open'").fetchone()[0]
 except Exception: clashes=0
 return dict(total=n+quick_open+projects_open+clashes,board=n,board_tasks=tasks,quick=quick_open,handoffs=projects_open,clashes=clashes)
def _wd_what(x):
 """What an approval is about, in one line. A lesson says its own name (1.261.1): twelve that wait all read "keep a lesson from board reviews as a memory of ..."."""
 name=str(x.get('name') or '').removeprefix('Lesson: ').strip() if x.get('kind')=='lesson' else ''
 return 'keep the lesson: '+name if name else str(x.get('what') or '')
def _needs_you(c,names,cache):
 tasks=[]; n=0
 try:
  rows=c.execute("SELECT * FROM board_tasks WHERE status='needs_you' ORDER BY updated DESC LIMIT ?",(WD_ROWS,)).fetchall()
  n=len(rows); tasks=[dict(_task_row(c,r,names,cache),why=_text(r['note'])) for r in rows[:WD_LIST]]
 except Exception as e:
  if 'board_' not in str(e): raise
 approvals=[]; waiting=0
 try:
  from hubstore.approvals import approvals_inbox
  w=approvals_inbox()['waiting']; waiting=len(w)
  approvals=[dict(kind=x.get('kind',''),project_name=names.get(x.get('project') or '',''),what=_cut(_wd_what(x),160),at=x.get('at')) for x in w[:WD_LIST]]
 except Exception: pass
 asking=[]
 try:
  from hubstore.agent_status import agent_status_list
  asking=[dict(agent=a['agent'],computer=a.get('computer_name') or '',project_name=a.get('project_name') or '',question=_text(a.get('task'),160))
   for a in agent_status_list() if a.get('state')=='asking' and not a.get('stale')]
 except Exception: pass
 return dict(total=n+waiting+len(asking),board=n,board_tasks=tasks,approvals=waiting,approval_items=approvals,asking=len(asking),asking_agents=asking[:WD_LIST])
def _plural(n,one,many=None): return f"{n} {one if n==1 else (many or one+'s')}"
def _wd_text(d,zone):
 """(title, body): the week in counts, within an alert's length (notify_send NT_TITLE_MAX, NT_BODY_MAX)."""
 start=datetime.datetime.fromtimestamp(d['start'],zone); end=datetime.datetime.fromtimestamp(d['end']-1,zone)
 span=f"{start.strftime('%b')} {start.day} to {end.strftime('%b')} {end.day}"
 title=_cut(f'{hub_name()}: week of {span}',80)
 s,b=d['saves'],d['board']
 if d['empty']: return title,f'A quiet week: no saves, board work or hand-offs from {span}. Nothing waits on you.'
 parts=[f"{_plural(s['total'],'save')} in {_plural(s['projects'],'project')} by {_plural(s['agents'],'agent')}"]
 if b['done'] or b['failed'] or b['added']: parts.append(f"board: {b['done']} done, {b['failed']} failed, {b['added']} added")
 q=d['handoffs']['quick']['sent']+d['handoffs']['projects']['sent']
 if q: parts.append(f"{_plural(q,'hand-off')} sent")
 body=f"{span}: "+'; '.join(parts)+'. '
 n,st=d['needs_you']['total'],d['stuck']['total']
 body+=(f"{n} {'thing needs' if n==1 else 'things need'} you" if n else 'Nothing needs you')+(f", {st} {'looks' if st==1 else 'look'} stuck." if st else '.')
 if (p:=d.get('people') or {}).get('week'): body+=f" {_plural(p['week'],'task for a person is','tasks for people are')} due this week"+(f", {p['late']} late." if p['late'] else '.')   # 1.262.0
 if d.get('room'): body+=f" {_plural(d['room'],'task')} ran on allowance that would have been lost."   # 1.274.0
 if (d.get('today') or {}).get('actions'): body+=' Today: '+d['today']['actions'][0]+'.'   # 1.155.0: the Work Log's daily list
 return title,_cut(body+' Status, Weekly digest has the rest.',300)
def _wd_build(start,end,now=None,zone=None):
 now=time.time() if now is None else now
 with connect() as c:
  conf=_wd_conf(c)
  if zone is None: zone=_wd_zone(conf)[0]
  names=_names(c); cache={}
  saves=_saves(c,start,end,names); board=_board(c,start,end,names,cache); hand,quick_open,projects_open=_handoffs(c,start,end,now)
  decided=_decided(c,start,end); stuck=_stuck(c,now,names,cache,quick_open,projects_open); needs=_needs_you(c,names,cache)
  try:
   from hubstore.work_log import wl_daily   # 1.155.0: the Work Log's daily list, as the digest's "Today" part
   today=wl_daily(c,now-86400,now)
  except Exception: today=None
  from hubstore.people_tasks import people_due_count
  people=dict(zip(('week','late'),people_due_count(c,now,days=6)))   # 1.262.0: numbers only: a kept digest holds no personal words
  from hubstore.plan_room import room_ran
  room=room_ran(c,start,end)   # 1.274.0
 agents=_agents(start,end)
 d=dict(start=start,end=end,saves=saves,board=board,agents=agents,handoffs=hand,approvals_decided=decided,stuck=stuck,needs_you=needs,today=today,people=people,room=room)
 d['empty']=not (saves['total'] or board['added'] or board['done'] or board['cancelled'] or board['failed'] or agents['reports'] or
  hand['quick']['sent'] or hand['projects']['sent'] or decided or stuck['total'] or needs['total'] or people['week'])
 d['title'],d['body']=_wd_text(d,zone)
 return d

# ---- sending and keeping -----------------------------------------------------------------------------------------------------------------
def _wd_hook(c,now,d,manual):
 if 'weekly' not in _wh_wanted(c): return
 data=dict(start=d['start'],end=d['end'],saves=d['saves']['total'],projects=d['saves']['projects'],agents=d['saves']['agents'],board_done=d['board']['done'],
  board_failed=d['board']['failed'],board_added=d['board']['added'],handoffs=d['handoffs']['quick']['sent']+d['handoffs']['projects']['sent'],
  needs_you=d['needs_you']['total'],stuck=d['stuck']['total'],title=d['title'],at=now,manual=bool(manual))
 c.execute('INSERT INTO webhook_events(at,type,project,data) VALUES(?,?,?,?)',(now,'digest.weekly','',json.dumps(data,sort_keys=True,ensure_ascii=False,default=str)))
def _wd_run(start,end,now,manual=False,send_empty=False):
 d=_wd_build(start,end,now)
 send=manual or send_empty or not d['empty']
 sent=notify_event('weekly',d['title'],d['body'],open='#status/digest') if send else False
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('INSERT INTO weekly_digest_log(at,period_start,period_end,title,body,data,sent,manual) VALUES(?,?,?,?,?,?,?,?)',
   (now,start,end,d['title'],d['body'],json.dumps(d,sort_keys=True,ensure_ascii=False,default=str),int(bool(sent)),int(bool(manual))))
  d['id']=c.execute('SELECT max(id) FROM weekly_digest_log').fetchone()[0]
  if send: _wd_hook(c,now,d,manual)
  c.execute('COMMIT')
 d.update(sent=sent,manual=bool(manual),at=now)
 return d
def _wd_tidy(c,now):
 c.execute('DELETE FROM weekly_digest_log WHERE at<?',(now-WD_LOG_DAYS*86400,))
 top=c.execute('SELECT coalesce(max(id),0) FROM weekly_digest_log').fetchone()[0]
 c.execute('DELETE FROM weekly_digest_log WHERE id<=?',(top-WD_LOG_MAX,))
def weekly_digest_tick(now=None):
 """Background (hubweb/maintenance.py, with the daily digest and the memory check): send the week's digest once its time has come. Returns
 the digest sent, or None."""
 now=time.time() if now is None else now
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _wd_tidy(c,now)
  conf=_wd_conf(c)
  if not conf['on']: c.execute('COMMIT'); return None
  due=_wd_due(conf,now)
  if due is None or float(conf.get('last') or 0)>=due: c.execute('COMMIT'); return None
  conf['last']=now; _wd_conf_set(c,conf)
  c.execute('COMMIT')
 return _wd_run(due-WD_DAYS*86400,due,now,send_empty=bool(conf['send_empty']))
def weekly_digest_preview():
 """Admin (portal), owner: the digest of the last seven days up to now, as it would be sent, without sending or keeping it."""
 now=time.time(); return _wd_build(now-WD_DAYS*86400,now,now)
def weekly_digest_now():
 """Admin (portal), owner: make the digest of the last seven days now, keep it and send its summary to the alert destinations that chose
 Weekly digest (even when the week was quiet). sent is false when alerts are off or no destination chose it."""
 now=time.time(); return _wd_run(now-WD_DAYS*86400,now,now,manual=True)
def _wd_row(r):
 return dict(id=r['id'],at=r['at'],start=r['period_start'],end=r['period_end'],title=r['title'],body=r['body'],sent=bool(r['sent']),manual=bool(r['manual']))
def weekly_digest_log(limit: int=WD_RECENT):
 """Admin (portal), owner: the latest digests, newest first: when, the week each covers, its summary and whether it was sent."""
 if isinstance(limit,bool) or not isinstance(limit,int): raise ValueError('limit must be a whole number')
 limit=max(1,min(limit,100))
 with connect() as c:
  return [_wd_row(r) for r in c.execute('SELECT id,at,period_start,period_end,title,body,sent,manual FROM weekly_digest_log ORDER BY at DESC,id DESC LIMIT ?',(limit,)).fetchall()]
def weekly_digest_get(id: int):
 """Admin (portal), owner: one kept digest in full (what weekly_digest_preview shows, as it was that week)."""
 if isinstance(id,bool) or not isinstance(id,int): raise ValueError('id must be a whole number')
 with connect() as c:
  r=c.execute('SELECT * FROM weekly_digest_log WHERE id=?',(id,)).fetchone()
 if not r: raise ValueError('No such digest: it may have been tidied away')
 try: d=json.loads(r['data'] or '{}')
 except ValueError: d={}
 d.update(_wd_row(r)); return d
