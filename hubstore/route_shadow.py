"""Routing shadow runs (hub 1.181.0; P2 SHADOW of the ranked proposals, docs/orchestration-roadmap.md; docs/routing-shadow.md).

Before an owner adopts new routing rules (hubstore/route_rules.py), a shadow run replays the board's recorded hand-outs of the last days
(board_attempts, with each task's role) under the rules in force and under the proposed rules, and reports:

- changed routes: the hand-outs that would go to another route (or wait) under the proposal, per role and per route;
- policy violations: recorded hand-outs whose route the proposed rules refuse (a cloud service under no_cloud, a computer left out, a cap);
- estimated cost ranges: the known cost of what was recorded (the cost ledger, hubstore/cost_ledger.py) against a low and high estimate for
  the proposal, from each route's own recorded costs; a route with no recorded cost is counted as unknown, never zero;
- quality: from model evaluations (hubstore/evals.py) that ran the route, as the share of criteria met; a route no evaluation covers is
  labelled unknown quality, and the run suggests the changed tasks as an evaluation set to measure it.

A shadow run reads the hub's records only: it makes no provider call, hands out nothing and changes no rule. Adopting the proposal is an
explicit step (route_shadow_adopt with approve=true) that also needs accept_unknown_quality=true when a changed route has unknown quality,
and it is refused when the rules at that level changed since the run. New table only; plain SQL."""
import hashlib, json, re, secrets, statistics, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore import route_rules as rr

SH_DAYS=(1,90); SH_LIMIT=2000; SH_KEEP=50; SH_EVAL_TASKS=20
ANY=re.compile(r'^any:([A-Za-z0-9._-]{1,60})@(.+)$')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS rs_runs(id TEXT PRIMARY KEY,project TEXT NOT NULL DEFAULT '',proposed TEXT NOT NULL,base_sha TEXT NOT NULL,
  result TEXT NOT NULL,created REAL NOT NULL,by TEXT NOT NULL DEFAULT '',adopted REAL,adopted_by TEXT NOT NULL DEFAULT '');
 ''')

def _sha(x): return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()
def _scope(project_id): return 'project:'+project_id if project_id else 'hub'

def _routes(c):
 """Every roster entry as a route the rules can judge: {id: {id, agent, model, machine, destination, label, enabled}} in roster order."""
 out={}
 for r in c.execute('SELECT id,target,agent,model,label,enabled FROM board_agents ORDER BY created,id'):
  out[r['id']]=dict(id=r['id'],agent=r['agent'] or '',model=r['model'] or '',machine=rr._machine_of(c,r['target']),
                    destination=rr._destination(r['agent'] or '',r['model'] or ''),label=r['label'] or r['id'],enabled=bool(r['enabled']))
 return out
def _route_of(c,routes,entry):
 if entry in routes: return routes[entry]
 m=ANY.match(entry or '')
 if m:
  r=dict(id=entry,agent=m.group(1),model='',machine=rr._machine_of(c,m.group(2)),label=f'{m.group(1)} on any computer',enabled=True)
  r['destination']=rr._destination(r['agent'],''); return r
 return None

def _attempts(c,project_id,since):
 q=('SELECT a.id,a.task,a.handoff,a.stage,a.entry,a.label,a.at,t.project,t.kind,t.size,t.title FROM board_attempts a JOIN board_tasks t ON t.id=a.task '
    'WHERE a.at>=?'+(' AND t.project=?' if project_id else '')+' ORDER BY a.at,a.id LIMIT ?')
 return [dict(r) for r in c.execute(q,(since,project_id,SH_LIMIT+1) if project_id else (since,SH_LIMIT+1))]
def _role(a):
 return rr.role_of(dict(kind=a['kind'],size=a['size'],title=a['title'],stage=a['stage'] or '',status='review' if a['stage']=='review' else ''))

def _costs(c,since):
 """Known cost per hand-off (cost ledger) and, per route and role, the known costs recorded for it."""
 by_handoff={}
 try:
  for r in c.execute('SELECT handoff,cost,unpriced,reports FROM cl_attempts WHERE at>=? AND handoff<>\'\'',(since-30*86400,)):
   if r['cost'] is not None and r['reports'] and not r['unpriced']: by_handoff[r['handoff']]=float(r['cost'])
 except Exception: pass
 return by_handoff

def _quality(c,entries):
 """Per roster entry: the newest finished evaluation that ran it, as {quality, evaluation, passed, cases}; nothing when none did."""
 out={}
 try: runs=c.execute("SELECT id,variants FROM eval_runs WHERE state='done' ORDER BY created DESC LIMIT 20").fetchall()
 except Exception: return out
 wanted=set(entries)
 for run in runs:
  vs=json.loads(run['variants'] or '[]')
  hit=[v for v in vs if v.get('entry') in wanted and v.get('entry') not in out]
  if not hit: continue
  try:
   from hubstore.evals import board_eval_compare
   cmp=board_eval_compare(run['id'])
  except Exception: continue
  for s in cmp['variants']:
   if s['entry'] in wanted and s['entry'] not in out and s['finished']:
    out[s['entry']]=dict(quality=s['quality'],evaluation=run['id'],passed=s['passed'],cases=s['cases'])
 return out

def _pick(rules,usage,role,candidates):
 """The route the rules give this hand-out: the first candidate in preference order that the rules allow, or (None, reason)."""
 ordered=sorted(enumerate(candidates),key=lambda x:(rr.prefer_rank(rules,role,x[1]['id']),x[0]))
 why=''
 for _,r in ordered:
  w=rr.judge(rules,usage,role,r)
  if not w: return r,''
  why=why or w
 return None,why or 'no route'

class _Usage:
 """Counts as the replay goes, per UTC day and per month, for the caps the rules check. Unknown costs do not count toward spend caps here
 (the replay says so), so a spend cap is never reached by costs nobody reported."""
 def __init__(self): self.days={}; self.months={}
 def of(self,at):
  d=time.strftime('%Y-%m-%d',time.gmtime(at)); m=d[:7]
  u=self.days.setdefault(d,dict(requests=0,by_role={},tokens=0,minutes=0,spend=0.0,unpriced_tokens=0))
  mm=self.months.setdefault(m,0.0)
  return dict(u,month_spend=mm,month=m,month_unpriced=0,active_assignments=0)
 def add(self,at,role,cost):
  d=time.strftime('%Y-%m-%d',time.gmtime(at)); self.of(at)
  u=self.days[d]; u['requests']+=1; u['by_role'][role]=u['by_role'].get(role,0)+1
  if cost: u['spend']+=cost; self.months[d[:7]]+=cost

def _rules_now(c,project_id):
 hub=rr._read(c,'hub'); proj=rr._read(c,'project:'+project_id) if project_id else rr._blank()
 return hub,proj

def route_shadow_run(proposed: dict,project_id: str='',days: int=14,by: str='web'):
 """Admin: replay the board's recorded hand-outs of the last `days` (1 to 90) under the routing rules in force and under `proposed` (the rules
 for the hub, or for project_id, in the shape setup_route_rules_set takes: {data, computers, roles, caps}). Reports changed routes, policy
 violations, cost ranges and quality (measured by an evaluation, or unknown). Makes no provider call and changes nothing; the run is kept for
 route_shadow_adopt."""
 if not isinstance(proposed,dict): raise ValueError('proposed is the rules to try: {data, computers, roles, caps}')
 if not isinstance(days,int) or isinstance(days,bool) or not SH_DAYS[0]<=days<=SH_DAYS[1]: raise ValueError('days is 1 to 90')
 if project_id and not rr.PROJECT_RE.match(project_id): raise ValueError('unknown project')
 clean=rr._clean(proposed,bool(project_id))
 now=time.time(); since=now-days*86400
 with connect() as c:
  if project_id and not c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): raise ValueError('unknown project')
  hub,proj=_rules_now(c,project_id)
  base_sha=_sha(hub if not project_id else proj)
  cur_eff,_=rr.effective(hub,proj)
  new_hub,new_proj=(hub,clean) if project_id else (clean,proj)
  new_eff,conflicts=rr.effective(new_hub,new_proj)
  routes=_routes(c); atts=_attempts(c,project_id,since); costs=_costs(c,since)
  more=len(atts)>SH_LIMIT; atts=atts[:SH_LIMIT]
  # each project's own rules apply to its own hand-outs when the hub's rules are the ones proposed
  proj_rules={}
  def eff_for(p,which):
   if project_id: return cur_eff if which=='cur' else new_eff
   if p not in proj_rules: proj_rules[p]=rr._read(c,'project:'+p) if p else rr._blank()
   return rr.effective(hub if which=='cur' else clean,proj_rules[p])[0]
  rows=[]; cur_u=_Usage(); new_u=_Usage(); route_costs={}
  for a in atts:
   k=a['handoff']; cost=costs.get(k)
   if cost is not None and a['entry']: route_costs.setdefault((a['entry'],_role(a)),[]).append(cost); route_costs.setdefault((a['entry'],''),[]).append(cost)
  for a in atts:
   role=_role(a); actual=_route_of(c,routes,a['entry'])
   cands=[r for r in routes.values() if r['enabled']]
   if actual and actual['id'] not in {r['id'] for r in cands}: cands=cands+[actual]
   ce,ne=eff_for(a['project'],'cur'),eff_for(a['project'],'new')
   if role=='delegation':   # the leader order decides breakdowns: only whether the proposal would refuse the recorded route
    cur_pick,new_pick=actual,actual
    cur_why=''; new_why=rr.judge(ne,new_u.of(a['at']),role,actual) if actual else ''
    if new_why: new_pick=None
   else:
    cur_pick,cur_why=_pick(ce,cur_u.of(a['at']),role,cands)
    new_pick,new_why=_pick(ne,new_u.of(a['at']),role,cands)
   viol=rr.judge(ne,new_u.of(a['at']),role,actual) if actual else ''
   cost=costs.get(a['handoff'])
   cur_u.add(a['at'],role,cost)
   if new_pick: new_u.add(a['at'],role,cost if new_pick is actual or (actual and new_pick['id']==actual['id']) else _mid(route_costs.get((new_pick['id'],role)) or route_costs.get((new_pick['id'],''))))
   rows.append(dict(task=a['task'],title=_cut(a['title'],120),project=a['project'],at=a['at'],role=role,recorded=a['entry'],recorded_label=(actual or {}).get('label') or a['label'] or a['entry'],
                    current=(cur_pick or {}).get('id',''),proposed=(new_pick or {}).get('id',''),proposed_label=(new_pick or {}).get('label',''),
                    waits=new_pick is None,why=new_why if new_pick is None else '',violation=viol,cost=cost,
                    changed=(cur_pick or {}).get('id','')!=(new_pick or {}).get('id','')))
  qual=_quality(c,{r['proposed'] for r in rows if r['proposed']}|{r['current'] for r in rows if r['current']})
 return _finish(project_id,clean,base_sha,days,rows,route_costs,qual,conflicts,more,routes,by,now)

def _mid(xs): return statistics.median(xs) if xs else None

def _finish(project_id,clean,base_sha,days,rows,route_costs,qual,conflicts,more,routes,by,now):
 changed=[r for r in rows if r['changed']]
 known=[r['cost'] for r in rows if r['cost'] is not None]
 low=high=0.0; unknown=0
 for r in rows:
  if not r['changed']:
   if r['cost'] is None: unknown+=1
   else: low+=r['cost']; high+=r['cost']
   continue
  if r['waits']: continue
  xs=route_costs.get((r['proposed'],r['role'])) or route_costs.get((r['proposed'],''))
  if xs: low+=min(xs); high+=max(xs)
  else: unknown+=1
 by_route={}
 for r in changed:
  key=(r['current'] or '(none)',r['proposed'] or '(waits)')
  x=by_route.setdefault(key,dict(current=key[0],proposed=key[1],proposed_label=r['proposed_label'] or 'waits on the board',hand_outs=0,roles=set()))
  x['hand_outs']+=1; x['roles'].add(r['role'])
 moves=[]
 for x in sorted(by_route.values(),key=lambda x:-x['hand_outs']):
  q=qual.get(x['proposed'])
  x['roles']=sorted(x['roles'])
  x['quality']=(dict(known=True,share=q['quality'],evaluation=q['evaluation'],text=f"{q['quality']:.0%} of criteria met in evaluation {q['evaluation']} ({q['passed']} of {q['cases']} cases passed)")
                if q else dict(known=x['proposed']=='(waits)',text='nothing runs, the work waits' if x['proposed']=='(waits)' else 'unknown quality: no evaluation has run this route'))
  moves.append(x)
 violations=[dict(task=r['task'],title=r['title'],recorded=r['recorded_label'],role=r['role'],why=r['violation']) for r in rows if r['violation']]
 unknown_q=sorted({m['proposed'] for m in moves if not m['quality']['known']})
 eval_tasks=list(dict.fromkeys(r['task'] for r in changed if r['role'] in ('simple','complex','review','documentation')))[:SH_EVAL_TASKS]
 result=dict(days=days,hand_outs=len(rows),changed=len(changed),waits=sum(1 for r in rows if r['waits']),violations=violations[:200],violation_count=len(violations),
  moves=moves,cost=dict(recorded_known=round(sum(known),4),recorded_unknown=sum(1 for r in rows if r['cost'] is None),
   proposed_low=round(low,4),proposed_high=round(high,4),proposed_unknown=unknown,
   text=(f"Recorded: ${sum(known):.2f} known" + (f", {sum(1 for r in rows if r['cost'] is None)} hand-out(s) with unknown cost" if any(r['cost'] is None for r in rows) else '') +
         f". Proposed: ${low:.2f} to ${high:.2f}" + (f", {unknown} hand-out(s) with unknown cost (not counted as zero)" if unknown else '') + '.')),
  unknown_quality=unknown_q,conflicts=conflicts,truncated=more,
  suggest_evaluation=dict(tasks=eval_tasks,variants=[x for x in dict.fromkeys([m['current'] for m in moves if m['current']!='(none)']+unknown_q) if x in routes][:4],
   text='Save these tasks as an evaluation set (Work Log, Evaluations) and run the current and proposed routes on them to measure quality.') if unknown_q and eval_tasks else None,
  rows=rows[-200:],
  notes=['A shadow run reads the hub\'s records only: no provider was called, nothing was handed out and no rule changed.',
         'Readiness at the time (a computer asleep, a usage limit) is not known to the replay: the current column is what the rules alone give.',
         'Costs nobody reported do not count toward spend caps in the replay, and count as unknown in the ranges.'])
 rid='rs_'+secrets.token_hex(6)
 with connect() as c:
  c.execute('INSERT INTO rs_runs(id,project,proposed,base_sha,result,created,by) VALUES(?,?,?,?,?,?,?)',
            (rid,project_id,json.dumps(clean,sort_keys=True),base_sha,json.dumps(result,default=str),now,str(by)[:80]))
  old=[r['id'] for r in c.execute('SELECT id FROM rs_runs ORDER BY created DESC').fetchall()[SH_KEEP:]]
  for i in old: c.execute('DELETE FROM rs_runs WHERE id=?',(i,))
 return dict(result,id=rid,project=project_id,proposed=clean)

def route_shadow_get(id: str):
 """Admin: a shadow run as it was made, with whether it was adopted."""
 with connect() as c:
  r=c.execute('SELECT * FROM rs_runs WHERE id=?',(id,)).fetchone()
 if not r: raise ValueError('No such shadow run')
 return dict(json.loads(r['result']),id=r['id'],project=r['project'],proposed=json.loads(r['proposed']),created=r['created'],by=r['by'],
             adopted=r['adopted'],adopted_by=r['adopted_by'])
def route_shadow_list(project_id: str=''):
 """Admin: the recent shadow runs, newest first (for the hub, or one project)."""
 with connect() as c:
  rows=c.execute('SELECT id,project,result,created,by,adopted FROM rs_runs WHERE project=? ORDER BY created DESC LIMIT 50',(project_id,)).fetchall()
 out=[]
 for r in rows:
  x=json.loads(r['result'])
  out.append(dict(id=r['id'],project=r['project'],created=r['created'],by=r['by'],adopted=r['adopted'],days=x['days'],hand_outs=x['hand_outs'],
                  changed=x['changed'],violations=x['violation_count'],unknown_quality=len(x['unknown_quality']),cost=x['cost']['text']))
 return dict(runs=out)

def route_shadow_adopt(id: str,approve: bool=False,accept_unknown_quality: bool=False,by: str='web'):
 """Admin: adopt a shadow run's proposed rules (Setup and routing, at the run's level). Without approve it shows what would be set. Refused
 when the rules at that level changed since the run (run it again), and, while a changed route has unknown quality, unless
 accept_unknown_quality is true."""
 if not isinstance(approve,bool) or not isinstance(accept_unknown_quality,bool): raise ValueError('approve and accept_unknown_quality are true or false')
 run=route_shadow_get(id)
 if run['adopted']: raise ValueError('This shadow run was already adopted')
 p=run['project']
 with connect() as c:
  hub,proj=_rules_now(c,p)
  if _sha(hub if not p else proj)!=_shabase(c,id): raise ValueError('The rules at this level changed since the shadow run: run it again before adopting')
 plan=dict(id=id,project=p,set=run['proposed'],changed=run['changed'],violations=run['violation_count'],unknown_quality=run['unknown_quality'],cost=run['cost']['text'])
 if run['unknown_quality'] and not accept_unknown_quality:
  plan['blocked']='Some routes the proposal moves work to have unknown quality: measure them with an evaluation, or adopt with accept_unknown_quality=true'
  if approve: raise ValueError(plan['blocked'])
 if not approve: return dict(plan,approved=False,next='Call again with approve=true to set these rules.')
 rr.setup_route_rules_set(p,data=run['proposed'].get('data') or '',computers=run['proposed'].get('computers') or [],roles=run['proposed'].get('roles') or {},
                          caps=run['proposed'].get('caps') or {})
 with connect() as c:
  c.execute('UPDATE rs_runs SET adopted=?,adopted_by=? WHERE id=?',(time.time(),str(by)[:80]+(' (unknown quality accepted)' if run['unknown_quality'] else ''),id))
 return dict(plan,approved=True)
def _shabase(c,id): return c.execute('SELECT base_sha FROM rs_runs WHERE id=?',(id,)).fetchone()['base_sha']
