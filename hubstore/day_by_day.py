"""Day by day (hub 1.296.0; hubweb/day_ops.py, static/js/day-by-day.js, docs/day-by-day.md): what happened across the projects, by day. Two reads, no table, nothing kept.

- days_counts: for a year, how many saves, finished tasks and deploys each day had. The span is cut where the clock changes, and SQL counts each piece from its midnight, so a day is the
  day of the person who looks, 23 or 25 hours long when it was. No file list is read: of a save only its time, and the few words that say who made it.
- days_look: one to seven days in full, by project: the saves (by whom, on which computer), the tasks that were finished, what went live, memories, lessons, sessions that ended, and the
  cost where it is known. The hub's own saves (its part of the start page, notes it merged) and runs of repeating jobs are numbers, not lines.
- A save counts as a person's when it was made in the portal; the rest came through a computer or an app, from an agent or a client.
- A person sees the projects they may read (admins.admin_reads), and of each kind what their role reads elsewhere. Tasks for people are the owners'. What agents wrote is cut and
  its secrets are taken out, as in the weekly digest.
- What the hub has tidied away is not there: finished deploys go after some days (data rules), and deploys_from says since when they are complete."""
import datetime, json, time
from hubstore.admins import _projects_of, admin_may
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import rt_task_days
from hubstore.lookups import _label, project
from hubstore.redact import redact
from hubstore.release_parts import RP_RE, rp_parse

DD_WEEKS=53; DD_SPAN=7; DD_LIST=60; DD_WHO=('','people','agents')
_OWN="metadata LIKE '%\"device\": \"AI Hub\"%'"   # as json.dumps writes it; the same words inside a text have their quotes escaped, so they never match
DD_PORTAL=('Web browser','Portal','Portal editor','Portal canvas','Quick notes')   # what the portal's own ways of saving call themselves: a person of a team saves under their name, not as 'web'
_PERSON="(metadata LIKE '%\"auth\": \"web\"%'"+''.join(f" OR metadata LIKE '%\"device\": \"{d}\"%'" for d in DD_PORTAL)+')'
def _dd_text(v,n=200): return _cut(redact(' '.join(str(v or '').split())),n)

# ---- days ------------------------------------------------------------------------------------------------------------------------------------
def _dd_zone(tz,utc_offset):
 from hubstore.routines import TZ_RE, _zone
 if not isinstance(tz,str) or tz and not TZ_RE.fullmatch(tz): raise ValueError('tz is a time zone name such as Europe/Berlin')
 if utc_offset is not None and (isinstance(utc_offset,bool) or not isinstance(utc_offset,int) or not -840<=utc_offset<=840): raise ValueError('utc_offset is minutes east of UTC')
 return _zone(tz,utc_offset)
def _start(day,zone): return datetime.datetime(day.year,day.month,day.day,tzinfo=zone).timestamp()
def dd_pieces(first,n,zone):
 """[(the first day's index, how many days, start, end)] of n days from first: runs of days of 24 hours, and each day of another length by itself."""
 starts=[_start(first+datetime.timedelta(days=i),zone) for i in range(n+1)]; out=[]
 for i in range(n):
  whole=abs(starts[i+1]-starts[i]-86400)<1
  if whole and out and out[-1][4]: a,k,s,_,w=out[-1]; out[-1]=(a,k+1,s,starts[i+1],w)
  else: out.append((i,1,starts[i],starts[i+1],whole))
 return [x[:4] for x in out]
def _dd_seen(c,actor,project_id,group):
 """The projects to count: None for all of them, else a list."""
 if project_id: project(c,project_id)
 mine=None
 if actor and actor.get('role')!='owner':
  r=c.execute('SELECT * FROM users WHERE id=?',(actor.get('user') or '',)).fetchone(); mine=set(_projects_of(c,dict(r))) if r else set()
 if project_id:
  if mine is not None and project_id not in mine: raise ValueError('Project not found')
  return [project_id]
 if group:
  if not isinstance(group,str) or len(group)>80: raise ValueError('group is the name of a group of projects')
  got={r[0] for r in c.execute('SELECT project FROM project_looks WHERE grp=?',(group,))}; return sorted(got if mine is None else got&mine)
 return None if mine is None else sorted(mine)
def _dd_in(col,ids): return ('',[]) if ids is None else (f" AND {col} IN ({','.join('?'*len(ids)) or 'NULL'})",list(ids))
def _dd_who(who):
 if who not in DD_WHO: raise ValueError('who is people, agents, or empty for both')
 return {'':'','people':' AND '+_PERSON,'agents':' AND NOT '+_PERSON}[who]
def _dd_task(who):
 from hubstore.board import _runs
 not_run,args=_runs(False); return f"kind='task' AND status='done' AND {not_run}"+{'':'','people':" AND assignee=''",'agents':" AND assignee<>''"}[who],args
def days_counts(tz: str='',utc_offset: int | None=None,weeks: int=DD_WEEKS,week_start: int=1,project_id: str='',group: str='',who: str='',_actor=None):
 """Admin (portal): how much happened on each day of the last weeks (1 to 53, whole weeks that begin on week_start, 0 Sunday to 6 Saturday), in your zone (tz, else utc_offset in
 minutes east of UTC, else UTC): days, {date: [saves, tasks finished, deploys that went live]} for the days that had any. project_id, group: only of these; who: people or agents."""
 for v,name,low,high in ((weeks,'weeks',1,DD_WEEKS),(week_start,'week_start',0,6)):
  if isinstance(v,bool) or not isinstance(v,int) or not low<=v<=high: raise ValueError(f'{name} is {low} to {high}')
 saved=_dd_who(who); zone,zone_name,note=_dd_zone(tz,utc_offset); now=time.time(); today=datetime.datetime.fromtimestamp(now,zone).date()
 first=today-datetime.timedelta(days=(today.isoweekday()-week_start)%7+(weeks-1)*7); n=(today-first).days+1; got={}
 with connect() as c:
  ids=_dd_seen(c,_actor,project_id,group); inside,args=_dd_in('project',ids); done,done_args=_dd_task(who)
  asks=[(0,'checkpoints','created',f'NOT {_OWN}{saved}',[]),(1,'board_tasks','COALESCE(finished,updated)',done,done_args)]
  if not who: asks.append((0,'pruned','created',"device<>'AI Hub'",[]))   # whose it was is not kept in a way that tells people from agents
  if who!='people': asks.append((2,'tasks','finished',"kind='sync' AND status='done'",[]))
  if who!='agents' and _owner(_actor): asks.append((1,'people_tasks','finished',"state='done'",[]))
  for at,days,start,end in dd_pieces(first,n,zone):
   for k,table,col,where,more in asks:
    for r in c.execute(f'SELECT CAST(({col}-?)/86400 AS INTEGER) AS d,count(*) AS n FROM {table} WHERE {col}>=? AND {col}<? AND {where}{inside} GROUP BY d',[start,start,end,*more,*args]):
     got.setdefault((first+datetime.timedelta(days=at+min(int(r['d']),days-1))).isoformat(),[0,0,0])[k]+=r['n']
 return dict(today=today.isoformat(),first=first.isoformat(),zone=zone_name,note=note,days=dict(sorted(got.items())),totals=[sum(v[i] for v in got.values()) for i in range(3)])
def _owner(actor): return not actor or actor.get('role')=='owner'

# ---- one day, or a few -------------------------------------------------------------------------------------------------------------------------
def _who_made(m,pruned=False):
 """(kind, who, on which computer or app) of a save's metadata."""
 auth=str(m.get('auth') or ''); device=str(m.get('device') or ''); model=str(m.get('model') or '')
 if auth=='web' or device in DD_PORTAL: return 'person','' if auth in ('','web') else _cut(auth,80),''
 return ('' if pruned else 'agent'),_cut(model if model!='Manual' else '',80),_cut(auth if auth and auth!='local' else device,80)
def _dd_part(summary):
 """(n, of how many, the title before the part words) of a save that says it is one part of several, else None. static/js/history.js (historyPart) goes by the same rule."""
 got=rp_parse(summary); title=summary[:RP_RE.search(summary).start()].rstrip(' \t\r\n,;:.([–—-').strip() if got else ''
 return (*got,title) if title else None
def days_look(date: str,days: int=1,tz: str='',utc_offset: int | None=None,project_id: str='',group: str='',who: str='',_actor=None):
 """Admin (portal): what happened from date (2027-01-08) on for days (1 to 7) in your zone, by project, the busiest first: saves (summary, by whom, on which computer), tasks finished,
 deploys that went live, memories, lessons kept, sessions of agents that ended, and cost where it is known. One save made in parts is one line: title, of (how many parts it says),
 over (its last part is there) and parts, newest first. Each list has at most 60 lines beside its whole number."""
 if isinstance(days,bool) or not isinstance(days,int) or not 1<=days<=DD_SPAN: raise ValueError(f'days is 1 to {DD_SPAN}')
 try: day=datetime.date.fromisoformat(date) if isinstance(date,str) and len(date)==10 else None
 except ValueError: day=None
 if not day or not 1971<=day.year<=2200: raise ValueError('date is a day such as 2027-01-08')
 saved=_dd_who(who); zone,zone_name,note=_dd_zone(tz,utc_offset); start,end=_start(day,zone),_start(day+datetime.timedelta(days=days),zone); role=(_actor or {}).get('role') or 'owner'; now=time.time(); out={}
 with connect() as c:
  ids=_dd_seen(c,_actor,project_id,group); inside,args=_dd_in('project',ids); names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}; span=[start,end,*args]
  def of(pid):
   pid=pid if pid in names else ''
   if pid not in out: out[pid]=dict(project=pid,name=names.get(pid,''),saves=[],saves_n=0,own_n=0,runs_n=0,run_saves_n=0,tasks=[],tasks_n=0,deploys=[],deploys_n=0,memories=[],memories_n=0,lessons=[],lessons_n=0,sessions=[],sessions_n=0,cost=None)
   return out[pid]
  def put(p,k,row):
   p[k+'_n']+=1
   if len(p[k])<DD_LIST: p[k].append(row)
  sets={}
  def put_save(pid,key,summary,row):
   """Newest first. A part joins the line of its save (same key, title and number of parts, each part once); a last part begins an earlier save."""
   part=_dd_part(summary); row['text']=_dd_text(summary)
   if not part: put(of(pid),'saves',row); return
   n,total,title=part; at=(pid,key,total,title.casefold()); had=sets.get(at)
   if had and n!=total and n not in had[0]:
    of(pid)['saves_n']+=1; had[0].add(n); line=had[1]; pick=lambda r: {k:r[k] for k in ('revision','at','text','pruned') if k in r}
    line.setdefault('parts',[pick(line)]).append(pick(row)); return
   sets[at]=({n},row); row.update(title=_dd_text(title),of=total,over=n==total); put(of(pid),'saves',row)
  from hubstore.board import _entry_label, _runs
  run,run_args=_runs(True)
  runs={r[0] for r in c.execute(f"SELECT handoff FROM board_attempts WHERE handoff<>'' AND at>=? AND at<? AND task IN (SELECT id FROM board_tasks WHERE {run})",[start-14*86400,end,*run_args])}   # the hand-offs of repeating jobs: their saves are one number
  for r in c.execute(f'SELECT project,revision,created,metadata FROM checkpoints WHERE created>=? AND created<?{inside}{saved} ORDER BY created DESC,revision DESC',span):
   m=json.loads(r['metadata']); p=of(r['project']); ev=str(m.get('event_id') or '')
   if m.get('device')=='AI Hub': p['own_n']+=1; continue
   if (ev[5:] if ev.startswith('task-') else ev[7:].split('/',1)[0] if ev.startswith('worker-') else '') in runs: p['run_saves_n']+=1; continue
   kind,by,on=_who_made(m); put_save(r['project'],str(m.get('auth') or m.get('device') or ''),str(m.get('summary') or ''),dict(revision=r['revision'],at=r['created'],kind=kind,by=by,on=on))
  if not who:
   for r in c.execute(f'SELECT project,revision,created,summary,model,device FROM pruned WHERE created>=? AND created<?{inside} ORDER BY created DESC,revision DESC',span):
    if r['device']=='AI Hub': of(r['project'])['own_n']+=1; continue
    kind,by,on=_who_made(dict(model=r['model'],auth=r['device']),True); put_save(r['project'],str(r['device'] or ''),str(r['summary'] or ''),dict(revision=r['revision'],at=r['created'],kind=kind,by=by,on=on,pruned=True))
  mine,mine_args=_dd_task(who); labels={}
  for r in c.execute(f"SELECT id,project,title,assignee,COALESCE(finished,updated) AS at FROM board_tasks WHERE COALESCE(finished,updated)>=? AND COALESCE(finished,updated)<? AND {mine}{inside} ORDER BY at DESC,id",[start,end,*mine_args,*args]):
   if r['assignee'] and r['assignee'] not in labels:
    e=c.execute('SELECT * FROM board_agents WHERE id=?',(r['assignee'],)).fetchone(); labels[r['assignee']]=_entry_label(c,e) if e else ''
   put(of(r['project']),'tasks',dict(id=r['id'],at=r['at'],text=_dd_text(r['title']),by=_cut(labels.get(r['assignee'],''),80),kind='agent' if r['assignee'] else 'person'))
  if who!='people':
   for r in c.execute(f"SELECT project,count(*) AS n FROM board_tasks WHERE COALESCE(finished,updated)>=? AND COALESCE(finished,updated)<? AND kind='task' AND status='done' AND {run}{inside} GROUP BY project",[start,end,*run_args,*args]): of(r['project'])['runs_n']+=r['n']
   if admin_may(role,'deploy_pipelines'):
    for r in c.execute(f"SELECT project,target,max(revision) AS revision,max(finished) AS at,count(*) AS n FROM tasks WHERE finished>=? AND finished<? AND kind='sync' AND status='done'{inside} GROUP BY project,target ORDER BY at DESC",span):
     p=of(r['project']); p['deploys_n']+=r['n']; p['deploys'].append(dict(revision=r['revision'],on=_label(c,r['target']),at=r['at'],times=r['n']))
   if admin_may(role,'agent_status_list'):
    titles={(r['device'],r['project'],r['agent']):(r['at'],r['title']) for r in c.execute(f"SELECT device,project,agent,at,title FROM conversations WHERE title<>''{inside}",args)}
    for r in c.execute(f"SELECT r.device,r.agent,r.session,r.project,r.at,s.task FROM agent_results r LEFT JOIN agent_status s ON s.device=r.device AND s.agent=r.agent AND s.session=r.session WHERE r.at>=? AND r.at<?{inside.replace('project','r.project')} ORDER BY r.at DESC",span):
     t=titles.get((r['device'],r['project'],r['agent'])); put(of(r['project']),'sessions',dict(agent=r['agent'],on=_label(c,r['device']),at=r['at'],text=_dd_text((t[1] if t and abs(t[0]-r['at'])<3600 else '') or r['task'],120)))
   if admin_may(role,'usage_cost'):
    from hubstore.usage_cost import _cost_of, _prices, _sums
    prices=_prices(c); cache={}
    for r in _sums(c,start,end,['project'],inside,args):
     cost,free=_cost_of(r,prices,cache); p=of(r['project']); x=p['cost'] or dict(cost=0.0,tokens=0,unpriced=0); x['cost']+=cost; x['unpriced']+=free; x['tokens']+=r['input']+r['output']+r['cache_read']+r['cache_write']; p['cost']=x
  if who!='agents' and _owner(_actor):
   for r in c.execute(f"SELECT id,project,words,who,who_name,finished FROM people_tasks WHERE state='done' AND finished>=? AND finished<?{inside} ORDER BY finished DESC",span): put(of(r['project']),'tasks',dict(id=r['id'],at=r['finished'],text=_dd_text(r['words']),by=_cut(r['who_name'],80),kind='person',person=True))
  if not who:
   seen=set(); q='SELECT project AS p,name,updated AS at FROM memories WHERE updated>=? AND updated<?'+inside+' UNION ALL SELECT scope AS p,name,saved AS at FROM memory_versions WHERE saved>=? AND saved<?'+inside.replace('project','scope')+' ORDER BY at DESC'
   for r in c.execute(q,span+span):
    if (r['p'],r['name']) in seen or not r['p'] and not _owner(_actor): continue
    seen.add((r['p'],r['name'])); put(of(r['p']),'memories',_dd_text(r['name'],100))
   if admin_may(role,'board_lessons'):
    for r in c.execute(f"SELECT project,name,title FROM board_lessons WHERE state='accepted' AND decided>=? AND decided<?{inside} ORDER BY decided DESC",span): put(of(r['project']),'lessons',_dd_text(r['name'] or r['title'],100))
  kept=now-rt_task_days(c)*86400
 rows=[p for p in out.values()]
 for p in rows:
  if p['cost']: p['cost']['cost']=round(p['cost']['cost'],4)
 rows.sort(key=lambda p:(not p['project'],-(p['saves_n']+p['run_saves_n']+3*p['tasks_n']+3*p['deploys_n']+p['sessions_n']+p['memories_n']+p['lessons_n']),p['name'].casefold()))
 return dict(date=date,days=days,start=start,end=end,zone=zone_name,note=note,projects=rows,deploys_from=kept if start<kept else 0)
