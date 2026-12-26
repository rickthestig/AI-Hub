"""How the Work Log and the board's lists were read before hub 1.275.0: one task after another, some eleven questions each. Kept only to compare (hub_tests/work_log_fast_cases.py); the text is that
of 1.274.0 but for two things: How work went takes the newest WL_SCAN tasks of the period (it took the oldest, which was a fault), and there is no paging in the search."""
import json, re, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _label
from hubstore.redact import redact
from hubstore.work_log import WL_BY, WL_DAYS_MAX, WL_OUTCOMES, WL_PAGE_MAX, WL_SCAN, _clean_filters, _median, wl_kind

def _handoff_rows(c,t):
 """Every hand-off of this task's work, oldest first: from board_attempts, plus the current one and those the timings and checks name."""
 ids=[r['handoff'] for r in c.execute('SELECT handoff FROM board_attempts WHERE task=? ORDER BY id',(t['id'],)) if r['handoff'] and r['handoff']!='api']
 for q in ('SELECT DISTINCT handoff FROM board_timings WHERE task=?','SELECT DISTINCT handoff FROM board_verify WHERE task=?'):
  try: ids+=[r[0] for r in c.execute(q,(t['id'],)) if r[0]]
  except Exception: pass
 if t['handoff'] and t['handoff']!='api': ids.append(t['handoff'])
 ids=list(dict.fromkeys(ids))
 if not ids: return []
 rows={r['id']:r for r in c.execute(f"SELECT * FROM prompt_handoffs WHERE id IN ({','.join('?'*len(ids))})",ids)}
 return [rows[i] for i in ids if i in rows]
def wl_outcome(c,t,deploys=None):
 """{state, label, verification, deployment, reviewed, unresolved}: the work's outcome kept apart from where it is deployed."""
 from hubstore.board_verify import bv_view
 try: v=bv_view(c,t['id'])
 except Exception: v=None
 ev=[r[0] for r in c.execute('SELECT text FROM board_events WHERE task=? ORDER BY id',(t['id'],))]
 reviewed=any(re.search(r'reviewed (?:it|the whole item|its \d+ finished)[^:]*: (?:PASS|accepted)',e) for e in ev)
 early=c.execute('SELECT 1 FROM board_early WHERE task=?',(t['id'],)).fetchone() if t['kind']=='task' else None
 unresolved=[f for f in (v or {}).get('findings',[]) if f.get('state')=='mismatch'] if v and not v.get('stale') else []
 st=t['status']
 if st in ('todo','underway','review'): state='waiting'
 elif st=='needs_you': state='failed' if t['tries'] or t['attempts'] or any(wl_kind(e)=='failure' for e in ev[-5:]) else 'waiting'
 elif st=='cancelled': state='failed'
 elif v and v.get('closed_by') and any(e.startswith('Marked done') for e in ev): state='closed_by_hand'
 elif early or (t['kind']=='product' and c.execute("SELECT 1 FROM board_tasks WHERE product=? AND status='cancelled'",(t['id'],)).fetchone()): state='partial'
 elif v and v['checked_verdict']=='verified' and not v.get('stale'): state='verified'
 else: state='unverified'
 deploys=deploys if deploys is not None else []
 dstates={d['state'] for d in deploys}
 rolled=any((d.get('recovery') or {}).get('state') in ('confirmed','none') for d in deploys) or any(wl_kind(e)=='rollback' for e in ev)
 dep='none' if not deploys else 'live' if dstates=={'live'} else 'rolled_back' if 'failed' in dstates and rolled else 'failed' if 'failed' in dstates else 'waiting'
 labels=dict(waiting='Not finished yet',partial='Partly done',failed='Failed or stopped',closed_by_hand='Closed by hand',unverified='Done, not verified',verified='Done and verified')
 return dict(state=state,label=labels[state],verification=(v or {}).get('verdict'),deployment=dep,reviewed=reviewed,unresolved=[dict(claim=f['claim'],evidence=f['evidence']) for f in unresolved[:10]],
  closed_by=(v or {}).get('closed_by'))
def _rows(device_id,c,f):
 from hubstore import board
 where,args=board._scope(device_id,c,f.get('project_id',''))
 since=f.get('since') or time.time()-90*86400; until=f.get('until') or time.time()+60
 kind=f.get('kind')
 return c.execute(f"SELECT * FROM board_tasks WHERE COALESCE(finished,updated)>=? AND created<=?{' AND kind=?' if kind else ''}{where} ORDER BY COALESCE(finished,updated) DESC LIMIT ?",
  (since,until,*([kind] if kind else []),*args,WL_SCAN)).fetchall()
def _model_of(c,h):
 """The model a hand-off ran with: the one asked for, else (any model was fine) the one its computer reported using most (the cost ledger's
 reports, hub 1.258.1); '' when neither is known."""
 if h['model']: return h['model']
 r=c.execute("SELECT r.model FROM cl_reports r JOIN cl_attempts a ON a.id=r.attempt WHERE a.handoff=? AND r.model<>'' GROUP BY r.model ORDER BY sum(r.output) DESC,r.model LIMIT 1",(h['id'],)).fetchone()
 return r[0] if r else ''
def _one_spelling(models):
 """Claude-Opus-5-5 and claude-opus-5-5 are one model: {the name in small letters: the name to show}."""
 return {m.lower():m for m in sorted(models)}   # small letters sort last, so they win
def _summary(c,t,attempts=None):
 hs=_handoff_rows(c,t)
 from hubstore.board_pickup import _provider
 models=sorted(_one_spelling({_model_of(c,h) for h in hs}-{''}).values()); hosts=sorted({_label(c,h['claimed_by']) for h in hs if h['claimed_by']})
 agents=sorted({r['label'] for r in c.execute('SELECT label FROM board_attempts WHERE task=?',(t['id'],)) if r['label']})
 fail=c.execute('SELECT text FROM board_failures WHERE task=?',(t['id'],)).fetchone()
 failure=fail[0] if fail else next((e[0] for e in c.execute('SELECT text FROM board_events WHERE task=? ORDER BY id DESC LIMIT 20',(t['id'],)) if wl_kind(e[0])=='failure'),'')
 from hubstore.board_verify import bv_view
 try: v=bv_view(c,t['id'])
 except Exception: v=None
 out=wl_outcome(c,t)
 try: cause=(c.execute('SELECT cause FROM board_failure_causes WHERE task=? ORDER BY id DESC LIMIT 1',(t['id'],)).fetchone() or [None])[0]   # 1.155.0
 except Exception: cause=None
 return dict(id=t['id'],title=t['title'],project=t['project'],kind=t['kind'],status=t['status'],created=t['created'],finished=t['finished'],cause=cause,
  outcome=out['state'],verification=out['verification'],reviewed=out['reviewed'],models=models,providers=sorted({_provider(m) for m in models if _provider(m)}),
  agents=agents,hosts=hosts,failure=_cut(redact(failure or ''),300),files=(v or {}).get('evidence',{}).get('touched',[])[:50] if v else [],
  tries=t['tries'],fixes=t['attempts'])
def _match(s,t,f):
 low=lambda x:(x or '').lower()
 if f.get('outcome') and s['outcome']!=f['outcome']: return False
 if f.get('model') and not any(low(f['model']) in low(m) for m in s['models']): return False
 if f.get('provider') and low(f['provider']) not in [low(p) for p in s['providers']]: return False
 if f.get('agent') and not any(low(f['agent']) in low(a) for a in s['agents']+s['hosts']): return False
 if f.get('file') and not any(low(f['file']) in low(p) for p in s['files']): return False
 if f.get('failure') and low(f['failure']) not in low(s['failure']) and low(f['failure'])!=low(s.get('cause')): return False
 if f.get('text') and low(f['text']) not in low(' '.join((t['title'],t['detail'] or '',t['result'] or ''))): return False
 return True
def work_log_search(device_id='web',filters: dict | None=None,offset: int=0,limit: int=50):
 """Find board work by date (since, until: seconds), project_id, file (a path or part of one it changed), agent (or computer), provider,
 model, outcome (waiting, partial, failed, closed_by_hand, unverified, verified), failure (words of its failure), text (words of its title,
 detail or answer) and kind (task or product). Newest first; each with its outcome, models, agents, files and failure. A key sees only the
 projects it may read."""
 f=_clean_filters(filters or {})
 if isinstance(offset,bool) or not isinstance(offset,int) or offset<0: raise ValueError('offset is 0 or more')
 if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=WL_PAGE_MAX: raise ValueError(f'limit is 1 to {WL_PAGE_MAX}')
 out=[]; total=0
 with connect() as c:
  for t in _rows(device_id,c,f):
   s=_summary(c,t)
   if not _match(s,t,f): continue
   total+=1
   if total>offset and len(out)<limit: out.append(s)
 return dict(filters=f,total=total,offset=offset,items=out)
def work_log_performance(device_id='web',days: int=30,by: str='model'):
 """How board work went over the last `days` (1 to 365), grouped by model, provider, agent, computer, type (size and job) or thinking (hub
 1.268.0: the step its first piece of work ran at, with attempts, and about what it cost for cost_tasks of the tasks): tasks (the sample count), first-pass success (done without a fix or a retry), corrections (fix rounds), interventions (times it needed you), retries,
 fallbacks (another agent took over), deployments, median wait (sent to taken) and run time (taken to answered), and tokens and cost where
 usage was reported, with cost_kind estimated (from prices) or reported (a tool's own figure). Groups with few samples say so (low_sample)."""
 if isinstance(days,bool) or not isinstance(days,int) or not 1<=days<=WL_DAYS_MAX: raise ValueError(f'days is 1 to {WL_DAYS_MAX}')
 if by not in WL_BY: raise ValueError('by is one of: '+', '.join(WL_BY))
 from hubstore import board
 from hubstore.board_pickup import _provider
 from hubstore.thinking import think_of
 since=time.time()-days*86400; groups={}
 with connect() as c:
  where,args=board._scope(device_id,c,'')
  for t in c.execute(f"SELECT * FROM board_tasks WHERE kind='task' AND created>=?{where} ORDER BY created DESC LIMIT ?",(since,*args,WL_SCAN)).fetchall()[::-1]:
   hs=_handoff_rows(c,t); meta={r['handoff']:dict(r) for r in c.execute('SELECT * FROM board_attempts WHERE task=?',(t['id'],))}
   work=[h for h in hs if (meta.get(h['id']) or {}).get('stage','work') in ('','work','fix')] or hs
   first=work[0] if work else None; model=(_model_of(c,first) if first else '').lower() if by in ('model','provider') else ''   # 1.258.1: in small letters, one model is one row
   if by=='model': key=model or '(not recorded)'
   elif by=='provider': key=_provider(model) or '(not recorded)'
   elif by=='agent': key=((meta.get(first['id']) or {}).get('label') if first else '') or '(not recorded)'
   elif by=='thinking': key=think_of(c,[first['id']]).get(first['id'],'set') if first else '(not recorded)'   # 1.268.0: the step its first piece of work ran at
   elif by=='computer': key=_label(c,first['claimed_by']) if first and first['claimed_by'] else '(not recorded)'
   else: key=t['size']+(' '+t['created_by'] if t['created_by'] not in ('web','controller','') else '')
   g=groups.setdefault(key,dict(key=key,tasks=0,done=0,first_pass=0,corrections=0,interventions=0,retries=0,fallbacks=0,deployments=0,wait=[],run=[],tokens=0,cost=0.0,cost_kinds=set(),attempts=0,known=0))
   ev=[r[0] for r in c.execute('SELECT text FROM board_events WHERE task=?',(t['id'],))]
   g['tasks']+=1
   fixes=sum(1 for e in ev if 'FIX' in e); fails=sum(1 for e in ev if wl_kind(e)=='failure')
   if t['status']=='done':
    g['done']+=1
    if not fixes and not fails: g['first_pass']+=1
   g['corrections']+=fixes; g['retries']+=fails
   g['interventions']+=sum(1 for e in ev if e.startswith('Needs you'))
   g['fallbacks']+=sum(1 for e in ev if 'took over' in e or 'out of usage' in e)
   g['deployments']+=sum(1 for e in ev if 'Deployment' in e or 'deploy' in e.lower() and 'approv' in e.lower())
   for h in work:
    if h['claimed'] and h['created']: g['wait'].append(h['claimed']-h['created'])
    if h['finished'] and h['claimed']: g['run'].append(h['finished']-h['claimed'])
   if by=='thinking':   # 1.268.0: about what it cost, from the cost ledger, for the tasks of which every run was reported; the rest is not known
    runs=c.execute("SELECT cost,unpriced FROM cl_attempts WHERE task=? AND handoff NOT IN ('','api')",(t['id'],)).fetchall(); g['attempts']+=len(hs)
    if runs and len(runs)>=len(hs) and all(x['cost'] is not None and not x['unpriced'] for x in runs): g['known']+=1; g['cost']+=sum(x['cost'] for x in runs)
    continue
   try:
    for u in c.execute('SELECT * FROM usage_tokens WHERE session IN ('+','.join('?'*len(hs))+')',[h['id'] for h in hs]) if hs else []:
     u=dict(u); g['tokens']+=sum(int(u.get(k) or 0) for k in ('input','output'))
     if u.get('cost') is not None: g['cost']+=float(u['cost']); g['cost_kinds'].add('reported')
   except Exception: pass   # usage reports keep no board session on this hub
 out=[]
 for g in groups.values():
  n=g['tasks']
  out.append(dict(key=g['key'],tasks=n,done=g['done'],first_pass_rate=round(g['first_pass']/g['done'],3) if g['done'] else None,corrections=g['corrections'],
   interventions=g['interventions'],retries=g['retries'],fallbacks=g['fallbacks'],deployments=g['deployments'],wait_median_s=_median(g['wait']),
   run_median_s=_median(g['run']),tokens=g['tokens'] or None,cost=round(g['cost'],4) if g['cost'] else None,cost_kind='reported' if g['cost_kinds'] else None,
   low_sample=n<5))
  if by=='thinking': out[-1].update(attempts=g['attempts'],cost_tasks=g['known'],cost=round(g['cost'],4) if g['known'] else None,cost_kind='about' if g['known'] else None)
 out.sort(key=lambda x:-x['tasks'])
 if by=='thinking':
  order=['set','low','medium','high','highest','unknown']; out.sort(key=lambda x:order.index(x['key']) if x['key'] in order else 9)
  return dict(days=days,by=by,groups=out,note='By the step the first piece of work of each task ran at. Cost is about what it would be at list prices, for the tasks of which every run was reported. Groups with fewer than 5 tasks say "few samples".')
 return dict(days=days,by=by,groups=out,note='Groups with fewer than 5 tasks say "few samples": compare them with care. Costs are only those a tool reported for a board run; the Usage page estimates the rest from prices.')
def board_counts(device_id='web',project_id=''):
 """The repeating jobs and completed_total of board_list."""
 from hubstore.board import OPEN, _finished_sql, _job_label, _runs, _scope
 with connect() as c:
  where,args=_scope(device_id,c,project_id); run,rargs=_runs(True)
  jobs={}
  for r in c.execute(f"SELECT t.id,t.kind,t.product,t.status,t.title,t.created_by,t.finished,t.updated,COALESCE(a.job,b.job,'') AS job,COALESCE(b.job,'') AS item_job FROM board_tasks t LEFT JOIN board_repeating a ON a.task=t.id LEFT JOIN board_repeating b ON b.task=t.product WHERE {run}{where}",(*rargs,*args)):
   if r['kind']=='task' and r['item_job']: continue   # an item's tasks count as the item
   job=r['job'] or r['created_by']
   j=jobs.get(job) or jobs.setdefault(job,dict(job=job,label=_job_label(job,c),open=0,needs_you=0,done=0,cancelled=0,last=None))
   if r['status'] in OPEN: j['open']+=1; j['needs_you']+=r['status']=='needs_you'
   else:
    j[r['status']]+=1; at=r['finished'] or r['updated']
    if not j['last'] or at>j['last']['at']: j['last']=dict(id=r['id'],title=r['title'],status=r['status'],at=at)
  fs,fa=_finished_sql('all')
  total=c.execute(f"SELECT count(*) FROM board_tasks WHERE status IN ('done','cancelled') AND {fs}{where}",(*fa,*args)).fetchone()[0]
  return sorted(jobs.values(),key=lambda j:(-j['open'],j['label'].lower())),total
