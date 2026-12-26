"""What runs next (hub 1.206.0; UX-18 in docs/orchestration-roadmap.md): one time-ordered preview of the routines, scheduled tests and
automation windows of the next hours (1.242.0: also flows that start by themselves, tasks kept for later and board work with "not before";
the same as days of a week: hubstore/week.py), with each one's time zone and computer, estimates labelled as such, clock changes before a run, and
two runs on one computer at the same time named as a conflict. A read: it changes and sends nothing."""
import json, time
from hubstore.db import connect

UP_HOURS_MAX=24*7
UP_SLOT=15*60   # a run with no known length is counted as 15 minutes when looking for overlaps

def _zone(name):
 try:
  from zoneinfo import ZoneInfo
  return ZoneInfo(name) if name else None
 except Exception: return None
def _clock_change(zone,now,at):
 """The clock change between now and at in this zone, in words, or ''."""
 z=_zone(zone)
 if z is None: return ''
 import datetime
 a=datetime.datetime.fromtimestamp(now,z).utcoffset();b=datetime.datetime.fromtimestamp(at,z).utcoffset()
 if a==b: return ''
 d=int((b-a).total_seconds()//60)
 return f'The clocks in {zone} move {"forward" if d>0 else "back"} {abs(d)} minutes before this run.'

def upcoming_runs(hours: float=48,_actor=None):
 """Admin (portal): what runs in the next `hours` (default 48, up to a week), oldest first: routines, scheduled tests, automation windows and
 (1.242.0) flows that start by themselves, tasks kept for later and board work with "not before" (kind flow, later, task; reason: why not now).
 Each item: kind, name, project, at (seconds since 1970), zone (the schedule's own time zone, '' for the hub's), hosts (labels), estimate
 (seconds, from the last run; null when unknown), estimate_label, note (a clock change before it), conflict (the other items on the same
 computer at the same time). conflicts lists each overlapping pair once. Changes nothing."""
 try: hours=float(hours)
 except (TypeError,ValueError): raise ValueError('hours is a number')
 hours=max(1.0,min(hours,float(UP_HOURS_MAX)))
 now=time.time();end=now+hours*3600;items=[]
 from hubstore.routines import routines_list
 from hubstore.plan_room import room_waiting
 with connect() as c: room=room_waiting(c,not _actor or _actor.get('role')=='owner')   # 1.274.0: without a time
 kept={x['id'] for x in room if x['kind']=='routine'}
 for r in routines_list().get('routines',[]):
  if r['id'] not in kept and r.get('next_run') and now<=r['next_run']<=end:
   items.append(dict(kind='routine',id=r['id'],name=r['name'],project='',at=r['next_run'],zone='',hosts=[r.get('to_label') or r.get('to') or 'the hub'],
                     host_keys=[r.get('to') or 'hub'],estimate=None,when=r.get('when','')))
 with connect() as c:
  pids=[x[0] for x in c.execute('SELECT DISTINCT project FROM mt_schedules')]
  names={x[0]:x[1] for x in c.execute('SELECT id,name FROM projects')}
  pols=[(x[0],json.loads(x[1])) for x in c.execute('SELECT project,policy FROM ac_policies')]
 from hubstore.maint_tests import maint_tests_get
 for pid in pids:
  try: got=maint_tests_get(pid)
  except ValueError: continue
  for s in got['schedules']:
   if s.get('next_at') and now<=s['next_at']<=end:
    items.append(dict(kind='test',id=s['id'],name=s['name'],project=pid,project_name=names.get(pid,pid),at=s['next_at'],zone=s.get('tz') or '',
                      hosts=[h['label'] for h in s['hosts']],host_keys=[h['key'] for h in s['hosts']],estimate=s.get('duration'),when=s.get('when','')))
 from hubstore.automation_control import window_next
 for pid,pol in pols:
  w=(pol or {}).get('window')
  if not w or pid not in names: continue
  for x in window_next(w,now,3):
   if x['opens']>end: break
   if x['opens']>=now: items.append(dict(kind='window',id=pid,name='Automation window opens',project=pid,project_name=names.get(pid,pid),at=x['opens'],
                                          until=x.get('closes'),zone=w.get('tz') or '',hosts=[],host_keys=[],estimate=None,when=''))
 from hubstore.week import wk_flows, wk_once
 with connect() as c:
  extra=[dict(i,at=max(due,now)) for i,due,_,_ in wk_flows(c,now,end) if due<=end]+wk_once(c,now,end,_actor)   # 1.242.0
 items+=[dict(i,host_keys=[],estimate=None) for i in extra]
 for it in items:
  it['estimate_label']=('About %d min (the last run took that long; an estimate)'%max(1,round(it['estimate']/60))) if it.get('estimate') else ('' if it['kind'] in ('window','flow','later','task') else 'Length unknown')
  it['note']=_clock_change(it['zone'],now,it['at'])
  it['conflict']=[]
 items.sort(key=lambda i:i['at'])
 conflicts=[]
 for i,a in enumerate(items):
  for b in items[i+1:]:
   if b['at']>=a['at']+(a['estimate'] or UP_SLOT): break
   same=set(a['host_keys'])&set(b['host_keys'])
   if same and a['kind']!='window' and b['kind']!='window':
    a['conflict'].append(b['name']);b['conflict'].append(a['name'])
    conflicts.append(dict(first=a['name'],second=b['name'],at=b['at'],hosts=sorted(set(a['hosts'])&set(b['hosts'])) or sorted(same)))
 for it in items: it.pop('host_keys',None)
 return dict(now=now,hours=hours,items=items,conflicts=conflicts,when_room=room)
