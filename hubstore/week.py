"""The week ahead (hub 1.242.0; docs/week.md): what runs next, as days. hubstore/upcoming.py lists the next run of each thing over some hours; here every
run of the next seven days is worked out from the same schedules and put on the day it falls on in your own time zone: routines, flows that start by
themselves, scheduled tests, automation windows, the hub's own update window, what is sent later, and board tasks and items with a "not before"; 1.262.0: the days tasks for people are due.
Runs of one thing on one day are one row with their count and times. A read: it changes and sends nothing."""
import datetime, json, time
from hubstore.db import connect
from hubstore.formats import _cut

WK_RUNS=2000; WK_TIMES=8   # runs of one thing worked out at most; times shown in one row
WK_KINDS=dict(routine='Routines',flow='Flows',test='Scheduled tests',tester='App tester',window='Automation windows',update='Update window',later='Sent later',task='Board tasks',person='Tasks for people')
def wk_once(c,now,end,actor=None):
 """What happens once between now and end: flows waiting for quiet, tasks kept for later, board work with "not before". For the 48 hours and the week.
 actor: who looks; only owners send quick tasks, so another admin sees no words of one."""
 from hubstore.send_later import _ls_view
 words=not actor or actor.get('role')=='owner'
 names={x[0]:x[1] for x in c.execute('SELECT id,name FROM projects')}; out=[]
 for r in c.execute("SELECT * FROM later_sends WHERE state='waiting' AND at<=? ORDER BY at",(end,)).fetchall():
  v=_ls_view(c,r,now,False); out.append(dict(kind='later',id=v['id'],name=v['name'] if words or v['routine'] else 'A quick task',project='',project_name='',at=max(v['at'],now),zone=v['tz'],hosts=[v['to_label']],when='When the usage limit resets' if v['kind']=='reset' else 'Once',reason=v['detail'],saved=bool(v['routine'])))   # saved: 1.255.0, a saved prompt's name is no quick task's words (hubstore/calendar_feed.py)
 for r in c.execute("SELECT t.id,t.title,t.project,n.at,n.tz FROM board_not_before n JOIN board_tasks t ON t.id=n.task WHERE n.at>? AND n.at<=? AND (t.status='todo' OR (t.kind='product' AND t.status='underway')) ORDER BY n.at",(now,end)).fetchall():
  out.append(dict(kind='task',id=r['id'],name=r['title'],project=r['project'],project_name=names.get(r['project'],''),at=r['at'],zone=r['tz'],hosts=[],when='Goes out from this time on, when its turn comes',reason=''))
 for r in c.execute("SELECT s.*,r.name,x.project FROM flow_starts s JOIN routines r ON r.id=s.routine JOIN recipes x ON x.routine=s.routine WHERE s.enabled=1 AND s.pending>0").fetchall():
  from hubstore.flow_starts import _fs_due
  at=max(now,_fs_due(c,r,now))
  if at<=end: out.append(dict(kind='flow',id=r['routine'],name=r['name'],project=r['project'],project_name=names.get(r['project'],''),at=at,zone='',hosts=[],when=f"After the save of revision {r['pending']}, once the project is quiet",reason=''))
 return out
def wk_flows(c,now,end):
 """The flows with a schedule: [(item without at, its planned time, which may have passed, schedule, zone)]."""
 from hubstore.flow_starts import _fs_flow, _fs_wait
 from hubstore.routines import _parse, _when, _zone
 names={x[0]:x[1] for x in c.execute('SELECT id,name FROM projects')}; out=[]
 for r in c.execute("SELECT * FROM flow_starts WHERE enabled=1 AND schedule<>'' AND next_run IS NOT NULL AND next_run<=?",(end,)).fetchall():
  f=_fs_flow(c,r['routine'])
  if not f: continue
  zone,name,_=_zone(r['tz'],r['utc_offset']); p=_parse(r['schedule'])
  out.append((dict(kind='flow',id=f['id'],name=f['name'],project=f['project'],project_name=names.get(f['project'],''),zone=r['tz'],hosts=[],when=_when(p,name),reason=_fs_wait(c,f,now)),r['next_run'],p,zone))
 return out
def _wk_times(p,zone,due,now,end):
 """The runs up to end. One that is due already counts as now, and the ones after it keep the rhythm of the planned time, as the hub starts them
 (1.258.1: counted from now, each later run stood at another time at every look, and the calendar feed gave each a new id)."""
 from hubstore.routines import _next
 out=[]; t=max(due,now)
 while t is not None and t<=end and len(out)<WK_RUNS: out.append(t); t=_next(p,zone,t,due)
 return out
def week_runs(tz: str='',utc_offset: int | None=None,days: int=7,_actor=None):
 """Admin (portal): everything that is due in the next days (7, 1 to 14), on the day it falls on in your zone (tz, else utc_offset in minutes east of UTC,
 else UTC): {days: [{date, items}]}, each item with kind, id, name, project, at (its first time that day), count, times (the first 8, seconds since
 1970), last, when (its schedule in words), hosts, zone, note (a clock change before it) and reason (why it would not run now). Changes nothing."""
 from hubstore.routines import TZ_RE, _parse, _when, _zone, routines_list
 from hubstore.upcoming import _clock_change
 if isinstance(days,bool) or not isinstance(days,int) or not 1<=days<=14: raise ValueError('days is 1 to 14')
 if not isinstance(tz,str) or (tz and not TZ_RE.fullmatch(tz)): raise ValueError('tz is a time zone name such as Europe/Berlin')
 if utc_offset is not None and (isinstance(utc_offset,bool) or not isinstance(utc_offset,int) or not -840<=utc_offset<=840): raise ValueError('utc_offset is minutes east of UTC')
 zone,zone_name,note=_zone(tz,utc_offset); now=time.time(); today=datetime.datetime.fromtimestamp(now,zone).date()
 last=today+datetime.timedelta(days=days); end=datetime.datetime(last.year,last.month,last.day,tzinfo=zone).timestamp()-1
 found=[]   # (item, its times)
 from hubstore.plan_room import room_waiting
 with connect() as c: room=room_waiting(c,not _actor or _actor.get('role')=='owner')   # 1.274.0: what waits for room in a plan has no time, so it stands apart
 kept={x['id'] for x in room if x['kind']=='routine'}
 for r in routines_list().get('routines',[]):
  if r['enabled'] and r['schedule'] and r.get('next_run') and r['id'] not in kept:
   found.append((dict(kind='routine',id=r['id'],name=r['name'],project='',project_name='',zone=r['tz'],hosts=[r.get('to_label') or 'any computer or app'],when=r['when'],reason=''),_wk_times(_parse(r['schedule']),_zone(r['tz'],r['utc_offset'])[0],r['next_run'],now,end)))
 with connect() as c:
  names={x[0]:x[1] for x in c.execute('SELECT id,name FROM projects')}; archived={x[0] for x in c.execute('SELECT project FROM project_flags')}
  for it,due,p,z in wk_flows(c,now,end): found.append((it,_wk_times(p,z,due,now,end)))
  for it in wk_once(c,now,end,_actor): found.append((it,[it.pop('at')]))
  from hubstore.maint_tests import _occurrences, _row as _mt_row
  for x in c.execute("SELECT * FROM mt_schedules WHERE state='on'").fetchall():
   s=_mt_row(x)
   if s['project'] not in names: continue
   from hubstore.lookups import _label
   found.append((dict(kind='test',id=s['id'],name=s['name'],project=s['project'],project_name=names[s['project']],zone=s['tz'],hosts=[_label(c,h) for h in s['hosts']],when=_when(_parse(s['schedule']),_zone(s['tz'],s['utc_offset'])[1]),reason=''),
    _occurrences(dict(s,last_planned=s['last_planned'] or s['created']),max(now,s['last_planned'] or 0),end,WK_RUNS)))   # counted from when it was made while nothing was planned, as the hub does
  from hubstore.app_tester import _at_default   # 1.322.0
  for x in c.execute("SELECT * FROM at_settings WHERE state='on'").fetchall():
   s=dict(_at_default(),**json.loads(x['data']))
   if not s['schedule'] or x['project'] not in names or x['project'] in archived: continue
   found.append((dict(kind='tester',id=x['project'],name='App tester',project=x['project'],project_name=names[x['project']],zone=s['tz'],hosts=[],when=_when(_parse(s['schedule']),_zone(s['tz'],s['utc_offset'])[1]),reason=''),
    _occurrences(dict(s,last_planned=x['last_planned'] or x['at']),max(now,x['last_planned'] or 0),end,WK_RUNS)))
  pols=[(x[0],json.loads(x[1])) for x in c.execute('SELECT project,policy FROM ac_policies')]
  from hubstore.updates import _up_settings
  from hubstore.lookups import _multi_user
  up=_up_settings(c) if _multi_user(c) else {}
 from hubstore.automation_control import window_next
 for pid,pol in pols:
  w=(pol or {}).get('window')
  if not w or pid not in names or pid in archived: continue
  for x in window_next(w,now,days+1):
   at=max(x['opens'],now)
   if at<=end: found.append((dict(kind='window',id=pid,name='Work may start by itself',project=pid,project_name=names[pid],zone=w.get('tz') or '',hosts=[],when='',reason='',until=x.get('closes')),[at]))
 a,b=up.get('window_start'),up.get('window_end')
 if a is not None and b is not None and a!=b:   # hours on the hub computer's own clock, as the updater reads them (updater/auto_run.py)
  d=datetime.datetime.fromtimestamp(now).replace(minute=0,second=0,microsecond=0)
  for k in range(days+1):
   o=(d+datetime.timedelta(days=k)).replace(hour=a); until=o.replace(hour=b)+datetime.timedelta(days=1 if b<=a else 0)
   if until.timestamp()>now and o.timestamp()<=end: found.append((dict(kind='update',id='',name='A hub update may install',project='',project_name='',zone='',hosts=['the hub'],when='Only an update that was approved',reason='',until=until.timestamp()),[max(o.timestamp(),now)]))
 board={(today+datetime.timedelta(days=k)).isoformat():[] for k in range(days)}
 owner=not _actor or _actor.get('role')=='owner'
 if owner or _actor.get('feed'):   # 1.262.0: the due days of tasks for people. Their words are for owners, as on the board (hubstore/people_tasks.py); the calendar feed says only that one is due
  from hubstore.people_tasks import people_due
  with connect() as c: due=people_due(c,now,end,(_actor or {}).get('user') or '')
  for t in due:
   day=today.isoformat() if t['late'] else t['day'] if not t['time'] else datetime.datetime.fromtimestamp(t['due'],zone).date().isoformat()
   if day not in board or t['late'] and not owner: continue
   d=datetime.date.fromisoformat(day); at=t['due'] if t['time'] and not t['late'] else datetime.datetime(d.year,d.month,d.day,tzinfo=zone).timestamp()
   board[day].append(dict(kind='person',id=t['id'],name=_cut(t['words'],200) if owner else '',project=t['project'] if owner else '',project_name=t['project_name'] if owner else '',zone=t['zone'],hosts=[t['who_label']] if owner else [],when='',reason='',
    at=at,last=at,count=1,times=[at],note='',all_day=not t['time'] or t['late'],late=t['late']))
 for it,times in found:
  by={}
  for t in times: by.setdefault(datetime.datetime.fromtimestamp(t,zone).date().isoformat(),[]).append(t)
  for day,ts in by.items():
   if day in board: board[day].append(dict(it,name=_cut(it['name'],200),at=ts[0],last=ts[-1],count=len(ts),times=ts[:WK_TIMES],note=_clock_change(it['zone'],now,ts[0])))
 return dict(now=now,zone=zone_name,note=note,today=today.isoformat(),kinds=WK_KINDS,days=[dict(date=d,items=sorted(x,key=lambda i:(i['at'],i['name']))) for d,x in board.items()],total=sum(len(x) for x in board.values()),when_room=room)
