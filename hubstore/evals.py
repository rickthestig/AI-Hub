"""Model and workflow evaluations from redacted replays (hub 1.164.0; December 20 review, larger proposal 2; docs/evaluations.md).

An owner picks finished board tasks and turns them into an EVALUATION SET: each case is the task's replay record (hubstore/board_replay.py:
its original revision, its instructions with secrets taken out, its size) together with its acceptance criteria that the hub can read itself
(hubstore/acceptance.py: file, text, check and claims; a criterion only a person can mark does not count here). A set is versioned: saving
it again makes a new version, and an old version never changes, so two runs of the same version use identical inputs.

An EVALUATION RUN runs every case of one version once for each VARIANT: a roster entry (the routing: which agent, model and computer), with
optional extra instructions (a prompt change) and skills to name (a skill change). The first variant is the baseline. Every run is a replay
preview of its own (no home computer, no deploy step, no secrets; deleted when it expires) held to its variant's agent, with the case's
criteria copied onto it, so the hub, not the worker, checks the result.

A run needs an explicit budget: how many runs at most, how much known spend at most (USD) and how many hours before the previews expire.
Runs that have not started are cancelled once the known spend reaches the budget. Cost comes from the usage the agents report for each run
(a tool's own figure, or an estimate from the hub's prices), and coverage is shown: a run with no usage report has unknown cost, never zero.

The comparison gives, per variant: cases finished, cases that met every criterion, the share of criteria met (quality), median run time,
retries, known cost with its coverage, and the model's price where the hub has one. A variant that is cheaper than the baseline but meets
fewer criteria is said to lose on quality. ADOPTING a variant's route (making its roster entry the first preferred route for a role in Setup
and routing) needs the owner's own press: a preview first, then approve=true. A variant that lost on quality, or did not finish every case,
cannot be adopted. Prompt and skill changes are shown, not adopted: they belong in the project's own instructions.

New tables only; plain SQL (SQLite and PostgreSQL)."""
import hashlib, json, re, secrets, statistics, time
from hubstore.db import connect
from hubstore.formats import _cut

EV_NAME=re.compile(r'[a-z0-9][a-z0-9-]{0,39}')
EV_CASES=20; EV_VARIANTS=(2,4); EV_RUNS_MAX=40; EV_COST_MAX=1000.0; EV_HOURS=(1,168); EV_PROMPT=2000; EV_SKILLS=5
EV_AUTO=('file','text','check','claims')
EV_ROLES=('simple','complex','review','documentation')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS eval_sets(name TEXT NOT NULL,version INTEGER NOT NULL,cases TEXT NOT NULL,fingerprint TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,by TEXT NOT NULL DEFAULT '',PRIMARY KEY(name,version));
 CREATE TABLE IF NOT EXISTS eval_runs(id TEXT PRIMARY KEY,set_name TEXT NOT NULL,set_version INTEGER NOT NULL,variants TEXT NOT NULL,budget TEXT NOT NULL,
  created REAL NOT NULL,expires REAL NOT NULL,state TEXT NOT NULL,budget_hit INTEGER NOT NULL DEFAULT 0,adopted TEXT NOT NULL DEFAULT '',by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS eval_results(run TEXT NOT NULL,variant TEXT NOT NULL,case_id TEXT NOT NULL,replay TEXT NOT NULL DEFAULT '',preview TEXT NOT NULL DEFAULT '',
  board_task TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,score TEXT NOT NULL DEFAULT '{}',PRIMARY KEY(run,variant,case_id));
 ''')

# ---- sets ----------------------------------------------------------------------------------------------------------------------------------
def _case(c,task_id,n):
 from hubstore.board_replay import rp_record
 from hubstore.acceptance import ac_criteria
 rec=rp_record(c,task_id)
 crit=[x for x in ac_criteria(c,task_id) if x['kind'] in EV_AUTO]
 if not crit: raise ValueError(f'{task_id} has no acceptance criteria the hub can check itself (file, text, check or claims): add some in its pop-up first')
 return dict(id=f'k{n}',task=task_id,title=rec['title'],project=rec['project'],base_revision=rec['base_revision'],size=rec['size'] or 'small',
  detail=rec['instructions']['detail'],references=rec['references'],criteria=crit,original_outcome=rec['outcome'])

def _fingerprint(cases):
 return hashlib.sha256(json.dumps(cases,sort_keys=True).encode()).hexdigest()[:16]

def board_eval_set_save(name: str,tasks: list,note: str='',append: bool=False,by: str='web'):
 """Admin: save a new version of an evaluation set from board tasks (up to 20): each becomes a case with its redacted replay record and the
 acceptance criteria the hub can check itself. append: keep the cases of the latest version and add these. Returns the new version."""
 if not isinstance(name,str) or not EV_NAME.fullmatch(name): raise ValueError('name is 1 to 40 lower case letters, digits and dashes')
 if not isinstance(tasks,list) or not tasks or not all(isinstance(t,str) and t for t in tasks): raise ValueError('tasks is a list of board task ids')
 note=str(note or '').strip()
 if len(note)>500: raise ValueError('note: up to 500 characters')
 with connect() as c:
  last=c.execute('SELECT * FROM eval_sets WHERE name=? ORDER BY version DESC LIMIT 1',(name,)).fetchone()
  keep=json.loads(last['cases']) if (append and last) else []
  ids=[k['task'] for k in keep]+[t for t in tasks if t not in {k['task'] for k in keep}]
  ids=list(dict.fromkeys(ids))
  if len(ids)>EV_CASES: raise ValueError(f'a set has up to {EV_CASES} cases')
  old={k['task']:k for k in keep}
  cases=[]
  for n,t in enumerate(ids,1):
   k=dict(old[t],id=f'k{n}') if t in old else _case(c,t,n)   # a kept case keeps its record: the inputs stay identical
   cases.append(k)
  version=(last['version'] if last else 0)+1
  c.execute('INSERT INTO eval_sets(name,version,cases,fingerprint,note,created,by) VALUES(?,?,?,?,?,?,?)',
            (name,version,json.dumps(cases),_fingerprint(cases),note,time.time(),str(by)[:80]))
 return board_eval_set_get(name,version)

def _set(c,name,version=None):
 r=(c.execute('SELECT * FROM eval_sets WHERE name=? AND version=?',(name,version)) if version else
    c.execute('SELECT * FROM eval_sets WHERE name=? ORDER BY version DESC LIMIT 1',(name,))).fetchone()
 if not r: raise ValueError('No such evaluation set'+(f' version {version}' if version else ''))
 return r

def board_eval_set_get(name: str,version: int | None=None):
 """Admin: one version of an evaluation set (the latest when version is left out): its cases, their criteria and its fingerprint."""
 with connect() as c:
  r=_set(c,name,version)
  return dict(name=r['name'],version=r['version'],fingerprint=r['fingerprint'],note=r['note'],created=r['created'],cases=json.loads(r['cases']))

def board_eval_sets():
 """Admin: every evaluation set with its versions and case counts, and the latest runs."""
 with connect() as c:
  sets={}
  for r in c.execute('SELECT name,version,cases,fingerprint,created FROM eval_sets ORDER BY name,version'):
   sets.setdefault(r['name'],[]).append(dict(version=r['version'],cases=len(json.loads(r['cases'])),fingerprint=r['fingerprint'],created=r['created']))
  runs=[_run_head(r) for r in c.execute('SELECT * FROM eval_runs ORDER BY created DESC LIMIT 30')]
 return dict(sets=[dict(name=k,versions=v) for k,v in sets.items()],runs=runs)

# ---- runs ----------------------------------------------------------------------------------------------------------------------------------
def _run_head(r):
 return dict(id=r['id'],set=r['set_name'],version=r['set_version'],state=r['state'],created=r['created'],expires=r['expires'],
  budget=json.loads(r['budget']),budget_hit=bool(r['budget_hit']),variants=[v['label'] for v in json.loads(r['variants'])],adopted=json.loads(r['adopted'] or 'null'))

def _variants(c,variants):
 if not isinstance(variants,list) or not EV_VARIANTS[0]<=len(variants)<=EV_VARIANTS[1]: raise ValueError('variants is a list of 2 to 4; the first is the baseline')
 roster={r['id']:dict(r) for r in c.execute('SELECT * FROM board_agents')}
 names={r[0] for r in c.execute('SELECT name FROM skills')}
 out=[]; labels=set()
 for n,v in enumerate(variants,1):
  if not isinstance(v,dict): raise ValueError('each variant is {entry, label, prompt, skills}')
  e=str(v.get('entry') or '')
  if e not in roster: raise ValueError(f'variant {n}: entry is a roster entry id (Board, Sub agents)')
  a=roster[e]
  if a['agent'].endswith('-cloud'): raise ValueError(f'variant {n}: a cloud agent cannot be evaluated here: it works from GitHub, not from a copy on the hub')   # 1.247.0
  think=v.get('thinking') or ''   # 1.268.0: the same model at two steps (hubstore/thinking.py)
  if think not in ('','set','low','medium','high','highest'): raise ValueError(f'variant {n}: thinking is low, medium, high, highest, set or empty')
  label=str(v.get('label') or '').strip() or ' · '.join(x for x in (a['label'] or a['agent'],a['model'],think and 'thinking '+('as set' if think=='set' else think)) if x) or e
  label=_cut(label,60)
  if label in labels: raise ValueError('each variant has its own label')
  labels.add(label)
  prompt=str(v.get('prompt') or '').strip()
  if len(prompt)>EV_PROMPT: raise ValueError(f'variant {n}: prompt is up to {EV_PROMPT} characters')
  skills=v.get('skills') or []
  if not isinstance(skills,list) or len(skills)>EV_SKILLS or not all(isinstance(s,str) and s in names for s in skills):
   raise ValueError(f'variant {n}: skills is a list of up to {EV_SKILLS} skill names from the skill store')
  out.append(dict(id=f'v{n}',label=label,thinking=think,entry=e,agent=a['agent'],model=a['model'] or '',target=a['target'],prompt=prompt,skills=list(dict.fromkeys(skills))))
 return out

def _budget(b,runs):
 if not isinstance(b,dict): raise ValueError('budget is {runs, cost_usd, hours}: an evaluation runs only within an explicit budget')
 n=b.get('runs'); cost=b.get('cost_usd'); hours=b.get('hours',24)
 if isinstance(n,bool) or not isinstance(n,int) or not 1<=n<=EV_RUNS_MAX: raise ValueError(f'budget runs is 1 to {EV_RUNS_MAX}')
 if isinstance(cost,bool) or not isinstance(cost,(int,float)) or not 0<cost<=EV_COST_MAX: raise ValueError(f'budget cost_usd is more than 0 and up to {EV_COST_MAX:g}')
 if isinstance(hours,bool) or not isinstance(hours,int) or not EV_HOURS[0]<=hours<=EV_HOURS[1]: raise ValueError(f'budget hours is {EV_HOURS[0]} to {EV_HOURS[1]}')
 if runs>n: raise ValueError(f'This needs {runs} runs (cases times variants) and the budget allows {n}: raise it, or use fewer cases or variants')
 return dict(runs=n,cost_usd=float(cost),hours=hours)

def _detail(case,v):
 from hubstore.board_replay import RP_NOTE
 parts=[case['detail']]
 if v['prompt']: parts.append('Extra instructions for this evaluation:\n'+v['prompt'])
 if v['skills']: parts.append('Use these skills from the skill store: '+', '.join(v['skills'])+'.')
 parts.append('Evaluation note: this run is one case of an evaluation. The hub checks the result against acceptance criteria it reads itself; say plainly what you did and did not do.')
 parts.append(RP_NOTE)
 return '\n\n'.join(p for p in parts if p)

def eval_start_case(rid,case,v,hours,now):
 """One case on one variant ({entry, label, prompt, skills, thinking}): a replay preview of its own, held to the variant's agent, with the case's criteria on it.
 {preview, task, replay}. Also for a run of an experiment (hub 1.324.0, hubstore/experiment_runs.py)."""
 from hubstore import board
 from hubstore.board_replay import _preview
 rec=dict(title=case['title'],task=case['task'],project=case['project'])
 pid=_preview(None,rec,case['base_revision'],v['label'],hours,now)
 bt=board.board_task_add(_cut('Evaluation: '+case['title'],200),_detail(case,v),project_id=pid,size=case['size'],kind='task',use_tools=True,thinking=v.get('thinking') or '')['id']
 rpid='rp_'+secrets.token_hex(6)
 with connect() as c:
  c.execute('INSERT INTO board_replay_pins(task,entry) VALUES(?,?) ON CONFLICT(task) DO UPDATE SET entry=excluded.entry',(bt,v['entry']))
  c.execute('INSERT INTO board_acceptance(task,criteria,updated,by) VALUES(?,?,?,?)',(bt,json.dumps(case['criteria']),now,'evaluation'))
  c.execute('INSERT INTO board_replays(id,task,kind,project,preview,revision,entry,board_task,created,expires,state,record) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
            (rpid,case['task'],'eval',case['project'],pid,case['base_revision'],v['entry'],bt,now,now+hours*3600,'running',json.dumps(dict(eval=rid,case=case['id']))))
 return dict(preview=pid,task=bt,replay=rpid)

def board_eval_run(name: str,variants: list,budget: dict,version: int | None=None,by: str='web'):
 """Admin: run every case of an evaluation set (version: the latest when left out) once per variant, each in an isolated replay preview held
 to the variant's roster entry, with the case's criteria copied onto it. variants: 2 to 4 of {entry, label, prompt, skills, thinking}, the first being
 the baseline. budget: {runs, cost_usd, hours}: the most runs (cases times variants), the most known spend in USD (runs not yet started are
 cancelled once it is reached) and the hours before the previews expire. Nothing deploys and no secrets are copied."""
 from hubstore import board
 now=time.time()
 with connect() as c:
  s=_set(c,name,version); cases=json.loads(s['cases'])
  vs=_variants(c,variants)
  bud=_budget(budget,len(cases)*len(vs))
 rid='ev_'+secrets.token_hex(6)
 with connect() as c:
  c.execute('INSERT INTO eval_runs(id,set_name,set_version,variants,budget,created,expires,state,by) VALUES(?,?,?,?,?,?,?,?,?)',
            (rid,s['name'],s['version'],json.dumps(vs),json.dumps(bud),now,now+bud['hours']*3600,'running',str(by)[:80]))
 for case in cases:
  for v in vs:
   got=eval_start_case(rid,case,v,bud['hours'],now); pid,bt,rpid=got['preview'],got['task'],got['replay']
   with connect() as c:
    c.execute('INSERT INTO eval_results(run,variant,case_id,replay,preview,board_task,state) VALUES(?,?,?,?,?,?,?)',(rid,v['id'],case['id'],rpid,pid,bt,'running'))
    board._event(c,case['task'],f"In evaluation {s['name']} v{s['version']} on {v['label']}",now)
 try: board.board_tick()
 except Exception: pass
 return board_eval_compare(rid)

# ---- scoring -------------------------------------------------------------------------------------------------------------------------------
def _cost(c,hids):
 """Tokens and cost of the runs' usage reports: (tokens, cost or None, covered, estimated)."""
 if not hids: return None,None,False,False
 rows=[dict(r) for r in c.execute('SELECT * FROM usage_tokens WHERE session IN ('+','.join('?'*len(hids))+')',hids)]
 if not rows: return None,None,False,False
 from hubstore.usage_cost import _prices,_price_for
 prices=_prices(c); cache={}; cost=0.0; tokens=0; unpriced=0; est=False
 for u in rows:
  tok=sum(int(u.get(k) or 0) for k in ('input','output','cache_read','cache_write')); tokens+=tok
  if u.get('cost') is not None: cost+=float(u['cost']); continue
  p=_price_for(prices,u.get('model') or '',cache)
  if not p: unpriced+=tok; continue
  a,b,cr,cw=p[1]; est=True
  cost+=(int(u.get('input') or 0)*a+int(u.get('output') or 0)*b+int(u.get('cache_read') or 0)*cr+int(u.get('cache_write') or 0)*cw)/1e6
 return tokens,round(cost,6),unpriced==0,est

def _final(t,hs):
 return t['status'] in ('done','cancelled','review','needs_you') or bool(hs and hs[-1]['finished'] and t['status']!='underway')

def _score(c,r):
 """Where one run stands: state (running, finished, expired or skipped) and its score."""
 from hubstore import work_log
 from hubstore.acceptance import ac_status
 t=c.execute('SELECT * FROM board_tasks WHERE id=?',(r['board_task'],)).fetchone()
 if not t: return dict(json.loads(r['score'] or '{}'),state='expired' if r['state']=='running' else r['state'])
 hs=work_log._handoff_rows(c,t)
 if t['status']=='cancelled' and not hs: return dict(state='skipped' if r['state']=='skipped' else 'expired')
 st=ac_status(c,t); auto=[x for x in st['criteria'] if x['kind'] in EV_AUTO]
 met=sum(1 for x in auto if x['state']=='met')
 secs=[h['finished']-h['claimed'] for h in hs if h['finished'] and h['claimed']]
 attempts=c.execute('SELECT count(*) FROM board_attempts WHERE task=?',(t['id'],)).fetchone()[0]
 fails=sum(1 for e in c.execute('SELECT text FROM board_events WHERE task=?',(t['id'],)) if work_log.wl_kind(e[0])=='failure')
 tokens,cost,covered,est=_cost(c,[h['id'] for h in hs])
 return dict(state='finished' if _final(t,hs) else 'running',met=met,total=len(auto),quality=round(met/len(auto),3) if auto else 0.0,
  passed=bool(auto) and met==len(auto),seconds=round(sum(secs),1) if secs else None,retries=max(0,attempts-1)+fails,tokens=tokens,cost=cost,
  cost_covered=covered,cost_estimated=est,status=t['status'],criteria=[dict(id=x['id'],state=x['state'],evidence=x['evidence']) for x in auto])

def _price_hint(c,model):
 from hubstore.usage_cost import _prices,_price_for
 p=_price_for(_prices(c),model or '',{}) if model else None
 return round(p[1][0]+p[1][1],4) if p else None   # USD per million input plus output tokens

def eval_sweep(now=None):
 """Running evaluations: cancel runs not yet started once the known spend reaches the budget, and close a run whose cases have all ended,
 keeping its scores after the previews are deleted. Returns how many runs changed."""
 now=now or time.time(); n=0
 with connect() as c:
  runs=[dict(r) for r in c.execute("SELECT * FROM eval_runs WHERE state='running'")]
 for run in runs:
  with connect() as c:
   rows=[dict(r) for r in c.execute('SELECT * FROM eval_results WHERE run=?',(run['id'],))]
   scores={(r['variant'],r['case_id']):_score(c,r) for r in rows}
   spent=sum(s.get('cost') or 0 for s in scores.values())
   bud=json.loads(run['budget'])
   if spent>=bud['cost_usd'] and not run['budget_hit']:
    for r in rows:
     t=c.execute('SELECT status,handoff FROM board_tasks WHERE id=?',(r['board_task'],)).fetchone()
     if t and t['status']=='todo' and not t['handoff']:
      c.execute("UPDATE board_tasks SET status='cancelled',note='Not started: the evaluation reached its spending budget',updated=? WHERE id=?",(now,r['board_task']))
      c.execute("UPDATE eval_results SET state='skipped' WHERE run=? AND variant=? AND case_id=?",(r['run'],r['variant'],r['case_id']))
      scores[(r['variant'],r['case_id'])]=dict(state='skipped')
    c.execute('UPDATE eval_runs SET budget_hit=1 WHERE id=?',(run['id'],)); n+=1
   for r in rows:
    s=scores[(r['variant'],r['case_id'])]
    if s['state'] in ('finished','expired') and r['state']=='running':
     c.execute('UPDATE eval_results SET state=?,score=? WHERE run=? AND variant=? AND case_id=?',(s['state'],json.dumps(s),r['run'],r['variant'],r['case_id']))
    elif s['state']=='finished':
     c.execute('UPDATE eval_results SET score=? WHERE run=? AND variant=? AND case_id=?',(json.dumps(s),r['run'],r['variant'],r['case_id']))   # a later check (claims) may land
   if all(s['state'] in ('finished','expired','skipped') for s in scores.values()) or run['expires']<=now:
    c.execute("UPDATE eval_runs SET state='done' WHERE id=?",(run['id'],)); n+=1
 return n

def board_eval_stop(id: str):
 """Admin: stop an evaluation: its runs not finished yet are cancelled; what finished is kept for the comparison."""
 now=time.time()
 with connect() as c:
  run=c.execute('SELECT * FROM eval_runs WHERE id=?',(id,)).fetchone()
  if not run: raise ValueError('No such evaluation run')
  for r in c.execute('SELECT * FROM eval_results WHERE run=?',(id,)).fetchall():
   c.execute("UPDATE board_tasks SET status='cancelled',note='The evaluation was stopped',updated=? WHERE id=? AND status NOT IN ('done','cancelled','review')",(now,r['board_task']))
 eval_sweep(now)
 with connect() as c: c.execute("UPDATE eval_runs SET state='done' WHERE id=?",(id,))
 return board_eval_compare(id)

# ---- comparison ----------------------------------------------------------------------------------------------------------------------------
def _summary(c,v,scores,ncases):
 fin=[s for s in scores if s['state']=='finished']
 costs=[s['cost'] for s in fin if s.get('cost') is not None and s.get('cost_covered')]
 secs=[s['seconds'] for s in fin if s.get('seconds') is not None]
 quality=round(sum(s['quality'] for s in fin)/ncases,3) if ncases else 0.0   # a case that did not finish counts as nothing met
 return dict(id=v['id'],label=v['label'],thinking=v.get('thinking') or '',entry=v['entry'],model=v['model'],prompt=v['prompt'],skills=v['skills'],cases=ncases,finished=len(fin),
  passed=sum(1 for s in fin if s['passed']),quality=quality,median_seconds=round(statistics.median(secs),1) if secs else None,
  retries=sum(s.get('retries') or 0 for s in fin),cost=round(sum(costs),4) if costs else None,cost_per_case=round(sum(costs)/len(costs),4) if costs else None,
  cost_coverage=f'{len(costs)} of {len(fin)}',cost_known=bool(fin) and len(costs)==len(fin),price_per_mtok=_price_hint(c,v['model']),
  skipped=sum(1 for s in scores if s['state']=='skipped'),expired=sum(1 for s in scores if s['state']=='expired'))

def _cheaper(a,b):
 """Is a cheaper than b? By measured cost per case when both are fully known, else by price list; None when unknown."""
 if a['cost_known'] and b['cost_known'] and a['cost_per_case'] is not None and b['cost_per_case'] is not None:
  return a['cost_per_case']<b['cost_per_case'],'measured'
 if a['price_per_mtok'] is not None and b['price_per_mtok'] is not None: return a['price_per_mtok']<b['price_per_mtok'],'price list'
 return None,''

def board_eval_compare(id: str):
 """Admin: an evaluation side by side: each variant's finished and passed cases, quality (share of criteria met; a case that did not finish
 counts as none met), median run time, retries, known cost and how much of it is covered by usage reports, the model's price, and per case
 who met what. Verdicts say which variants are cheaper or faster than the baseline and which lose on quality; recommended is the best quality,
 then the lower cost."""
 eval_sweep()
 with connect() as c:
  run=c.execute('SELECT * FROM eval_runs WHERE id=?',(id,)).fetchone()
  if not run: raise ValueError('No such evaluation run')
  vs=json.loads(run['variants']); s=_set(c,run['set_name'],run['set_version']); cases=json.loads(s['cases'])
  rows={(r['variant'],r['case_id']):dict(r) for r in c.execute('SELECT * FROM eval_results WHERE run=?',(id,))}
  scored={k:(_score(c,r) if r['state']=='running' else dict(json.loads(r['score'] or '{}'),state=r['state'])) for k,r in rows.items()}
  sums=[_summary(c,v,[scored[(v['id'],k['id'])] for k in cases if (v['id'],k['id']) in scored],len(cases)) for v in vs]
 base=sums[0]; verdicts=[]
 for x in sums[1:]:
  cheap,how=_cheaper(x,base)
  dq=round(x['quality']-base['quality'],3)
  if cheap and dq<0: word=f"cheaper ({how}) but loses on quality: {x['quality']:.0%} of criteria met against {base['quality']:.0%}"
  elif cheap and dq>=0: word=f"cheaper ({how}) with quality as good or better ({x['quality']:.0%} against {base['quality']:.0%})"
  elif dq<0: word=f"loses on quality: {x['quality']:.0%} of criteria met against {base['quality']:.0%}"
  elif dq>0: word=f"better quality: {x['quality']:.0%} of criteria met against {base['quality']:.0%}"+('' if cheap is None else ', at a higher cost')
  else: word='the same quality as the baseline'+('' if cheap is None else ', at a higher cost')
  if x['median_seconds'] is not None and base['median_seconds'] is not None:
   word+=f"; median run {x['median_seconds']:g} s against {base['median_seconds']:g} s"
  verdicts.append(dict(variant=x['id'],label=x['label'],cheaper=cheap,cheaper_by=how,quality_delta=dq,loses_on_quality=dq<0,text=word))
 done=run['state']=='done'
 best=sorted(sums,key=lambda x:(-x['quality'],x['cost_per_case'] if x['cost_per_case'] is not None else float('inf'),x['median_seconds'] or float('inf')))[0]
 per_case=[dict(id=k['id'],title=k['title'],task=k['task'],results={v['id']:scored.get((v['id'],k['id']),{}) for v in vs}) for k in cases]
 notes=['Costs count only runs with usage reports; a run without one has unknown cost, not zero (cost_coverage).']
 if run['budget_hit']: notes.append('The spending budget was reached: runs not yet started were cancelled.')
 if any(x['finished']<x['cases'] for x in sums): notes.append('Some cases did not finish: they count as no criteria met.')
 return dict(_run_head(run),fingerprint=s['fingerprint'],variants=sums,verdicts=verdicts,recommended=best['id'] if done else '',cases=per_case,
  spent=round(sum(x['cost'] or 0 for x in sums),4),notes=notes)

def board_eval_results(id: str):
 """Admin: same as board_eval_compare (kept for the portal's naming)."""
 return board_eval_compare(id)

# ---- adoption ------------------------------------------------------------------------------------------------------------------------------
def board_eval_adopt(id: str,variant: str,role: str='simple',project_id: str='',approve: bool=False,by: str='web'):
 """Admin: adopt a variant's route: its roster entry becomes the first preferred route for a role (simple, complex, review or documentation)
 in Setup and routing, for the hub (project_id '') or one project. Without approve it only shows what would change. A variant can be
 adopted when its evaluation has ended, it finished every case and it did not lose on quality to the baseline; prompt and skill changes are
 shown, not adopted."""
 from hubstore import route_rules
 if role not in EV_ROLES: raise ValueError('role is '+', '.join(EV_ROLES))
 if not isinstance(approve,bool): raise ValueError('approve is true or false')
 cmp=board_eval_compare(id)
 v=next((x for x in cmp['variants'] if x['id']==variant),None)
 if not v: raise ValueError('No such variant in this evaluation')
 if cmp['state']!='done': raise ValueError('The evaluation is still running: adopt a route once it has ended')
 if v['finished']<v['cases']: raise ValueError(f"{v['label']} finished {v['finished']} of {v['cases']} cases: run the evaluation again before adopting it")
 vd=next((x for x in cmp['verdicts'] if x['variant']==variant),None)
 if vd and vd['loses_on_quality']: raise ValueError(f"{v['label']} loses on quality to the baseline ({vd['text']}): it cannot be adopted")
 with connect() as c:
  if not c.execute('SELECT 1 FROM board_agents WHERE id=?',(v['entry'],)).fetchone(): raise ValueError('That roster entry is gone (Board, Sub agents)')
  if project_id and not c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): raise ValueError('unknown project')
  scope='project:'+project_id if project_id else 'hub'
  rules=route_rules._read(c,scope)
 old=list(((rules.get('roles') or {}).get(role) or {}).get('prefer') or [])
 new=[v['entry']]+[x for x in old if x!=v['entry']]
 new=new[:route_rules.MAX_PREFER]
 left=[x for x in (('prompt',v['prompt']),('skills',', '.join(v['skills'])),('thinking',v['thinking'])) if x[1]]
 plan=dict(evaluation=id,variant=variant,label=v['label'],role=role,project=project_id,prefer_before=old,prefer_after=new,
  not_adopted=[f'{k}: {_cut(t,200)}' for k,t in left],
  note='Prompt and skill changes are not adopted here: add them to the project\'s instructions yourself.'+(' Set the thinking step in Settings, General, Thinking.' if v['thinking'] else '') if left else '')
 if not approve: return dict(plan,approved=False,next='Call again with approve=true to make the change.')
 roles=dict(rules.get('roles') or {}); cur=dict(roles.get(role) or {}); cur['prefer']=new; roles[role]=cur
 route_rules.setup_route_rules_set(project_id,data=rules.get('data') or '',computers=rules.get('computers') or [],roles=roles,caps=rules.get('caps') or {})
 with connect() as c:
  c.execute('UPDATE eval_runs SET adopted=? WHERE id=?',(json.dumps(dict(variant=variant,label=v['label'],role=role,project=project_id,at=time.time(),by=str(by)[:80])),id))
 return dict(plan,approved=True)
