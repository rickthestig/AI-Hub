"""The Work Log (hub 1.155.0; Work Log P1, "make the Work Log useful"; docs/work-log.md).

A project member answers what changed, who verified it, what is running and what needs attention from one task:

- Timeline (work_log_task): every step of one board task or item in order: dispatch, pickup, provider switches and take-overs, each attempt
  (agent, model, host, how long, the revisions it saved with what each changed, its live output's tail, its screenshots), the checks of its
  claims (hubstore/board_verify.py), review and fixes, approvals, deployment and recovery. Each result links to its exact revision.
- Outcome (wl_outcome): waiting, partial, failed, closed by hand, unverified or verified, kept apart from the deployment (none, waiting, live,
  failed, rolled back): a task can pass review and later roll back, and both are kept, with any findings still unresolved.
- Search and reports (work_log_search, work_log_export): by date, project, file, agent, provider, model, outcome, failure reason or words; saved
  filters (work_log_filter_*); Markdown, JSON or CSV. work_log_daily: approvals waiting, stalled work, repeated failures, unchecked or
  mismatched finished work and the actions they suggest; the weekly digest carries it as its "Today" part.
- Performance (work_log_performance): first-pass success, corrections, interventions, retries, fallbacks, deployments, wait and run time, tokens
  and cost by task type, model, agent or computer, with sample counts, and estimated costs told apart from costs a tool reported.

Every view keeps project permissions: a key sees only the tasks of projects it may read (the board's own scope), and text is redacted.
Since hub 1.275.0 a search and How work went read one kept row for each finished task (hubstore/work_sum.py), and the page that is shown is read in sets
(hubstore/read_sets.py).
New tables only; plain SQL (SQLite and PostgreSQL)."""
import csv, functools, io, json, re, secrets, statistics, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _label
from hubstore.read_sets import ReadSets
from hubstore.redact import redact
from hubstore.work_sum import WS_COLS, _pieces, ws_failures, ws_files, ws_models, ws_partial, ws_read, ws_sets, ws_state

WL_DAYS_MAX=365; WL_SCAN=3000; WL_PAGE_MAX=200; WL_FILTERS_MAX=50; WL_TAIL=1500
WL_OUTCOMES=('waiting','partial','failed','closed_by_hand','unverified','verified')
WL_DEPLOYS=('none','waiting','live','failed','rolled_back')
WL_BY=('model','agent','computer','type','provider','thinking')   # thinking: 1.268.0 (hubstore/thinking.py)

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_attempts(id INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT NOT NULL,handoff TEXT NOT NULL DEFAULT '',stage TEXT NOT NULL DEFAULT '',
  entry TEXT NOT NULL DEFAULT '',label TEXT NOT NULL DEFAULT '',at REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS board_attempts_task ON board_attempts(task,id);
 CREATE INDEX IF NOT EXISTS board_attempts_handoff ON board_attempts(handoff);
 CREATE TABLE IF NOT EXISTS work_log_filters(id TEXT PRIMARY KEY,owner TEXT NOT NULL,name TEXT NOT NULL,filters TEXT NOT NULL,created REAL NOT NULL);
 ''')

def wl_attempt(c,task_id,handoff,stage,entry,label,now=None):
 """The board sent a piece of work (hubstore/board.py _hand_out): remember it, so the timeline keeps every attempt, not only the last."""
 c.execute('INSERT INTO board_attempts(task,handoff,stage,entry,label,at) VALUES(?,?,?,?,?,?)',(task_id,handoff or '',stage or '',entry or '',_cut(label or '',120),now or time.time()))

# ---- one task's timeline ------------------------------------------------------------------------------------------------------------------
KINDS=(('close',r'^(?:Marked done|Cancelled|Done\b|Every task is done)'),('rollback',r'roll(?:ed)? ?back|Recovery'),('deploy',r'[Dd]eploy'),
 ('check',r'^Checked its|claims|checks? (?:passed|failed)|integration'),('approval',r'[Aa]pprov|landed in revision|staged change'),
 ('finish',r'finished it|handed back'),('fix',r'FIX|[Ss]ent back|same fix'),('review',r'review'),
 ('provider',r'out of usage|took over|offered to another|fallback|[Ff]ailed over|low on usage'),
 ('failure',r'^Failure cause|could not|failed|[Ee]xpired|error|refused'),('pickup',r'took it|not checked in|printed nothing|nobody has taken|[Nn]obody at'),
 ('dispatch',r'^(?:Handed to|Sent |Offered|Asked |Made by|Added )'))
KIND_RE=[(k,re.compile(rx)) for k,rx in KINDS]
@functools.lru_cache(maxsize=2048)   # 1.275.0: each line is asked about several times
def wl_kind(text):
 for k,rx in KIND_RE:
  if rx.search(text or ''): return k
 return 'note'

HAND_COLS='id,from_device,to_device,agent,created,status,claimed_by,claimed,finished,model,lease_saved,worker_proposal,project'
def _handoff_rows(c,t,cols='*'):
 """Every hand-off of this task's work, oldest first: from board_attempts, plus the current one and those the timings and checks name."""
 ids=[r['handoff'] for r in c.execute('SELECT handoff FROM board_attempts WHERE task=? ORDER BY id',(t['id'],)) if r['handoff'] and r['handoff']!='api']
 for q in ('SELECT DISTINCT handoff FROM board_timings WHERE task=?','SELECT DISTINCT handoff FROM board_verify WHERE task=?'):
  try: ids+=[r[0] for r in c.execute(q,(t['id'],)) if r[0]]
  except Exception: pass
 if t['handoff'] and t['handoff']!='api': ids.append(t['handoff'])
 ids=list(dict.fromkeys(ids))
 if not ids: return []
 return [r for i in ids for r in c.execute(f'SELECT {cols} FROM prompt_handoffs WHERE id=?',(i,))]   # 1.275.0: one id at a time, so a list reads them in one set

def _tagged_saves(c,project_id,h):
 if not project_id: return []
 tags=('task-'+h['id'],); pre='worker-'+h['id']+'/'
 out=[]
 for r in c.execute('SELECT revision,metadata FROM checkpoints WHERE project=? AND created>=? ORDER BY revision LIMIT 200',(project_id,(h['created'] or 0)-5)):
  try: ev=str(json.loads(r['metadata']).get('event_id') or '')
  except (TypeError,ValueError): ev=''
  if ev in tags or ev.startswith(pre): out.append(r['revision'])
 if h['lease_saved'] and h['lease_saved'] not in out: out.append(h['lease_saved'])
 if h['worker_proposal']:
  p=c.execute('SELECT revision FROM change_proposals WHERE id=?',(h['worker_proposal'],)).fetchone()
  if p and p['revision'] and p['revision'] not in out: out.append(p['revision'])
 return sorted(set(out))

def _rev_change(c,project_id,rev):
 try:
  a=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,rev-1)).fetchone()
  b=c.execute('SELECT manifest,metadata,created FROM checkpoints WHERE project=? AND revision=?',(project_id,rev)).fetchone()
  if not b: return dict(revision=rev,kept=False)
  old=json.loads(a[0]) if a else {}; new=json.loads(b['manifest']); meta=json.loads(b['metadata'] or '{}')
 except (TypeError,ValueError): return dict(revision=rev,kept=False)
 added=sorted(set(new)-set(old)); removed=sorted(set(old)-set(new)); changed=sorted(p for p in set(old)&set(new) if old[p]!=new[p])
 return dict(revision=rev,kept=True,at=b['created'],summary=_cut(redact(str(meta.get('summary') or '')),200),added=added[:30],removed=removed[:30],changed=changed[:30],
  counts=[len(added),len(removed),len(changed)])

def _deploy_of(c,project_id,revs):
 """Where the newest revision this task saved went: each home's state (live, failed, waiting ...) and recovery, or [] with no home."""
 if not project_id or not revs: return []
 from hubstore.deploys import _home
 out=[]
 for (d,) in c.execute('SELECT device FROM homes WHERE project=? ORDER BY device',(project_id,)).fetchall():
  try: h=_home(c,project_id,d,max(revs))
  except Exception: continue
  # 1.312.6: when that was: the end of the first deploy that brought it there, the last failure, or since when it waits; None when no task says so
  k=h.get('task') or {}; first=c.execute("SELECT min(finished) FROM task_logs WHERE project=? AND target=? AND status='done' AND revision>=?",(project_id,d,max(revs))).fetchone()[0] if h['state']=='live' else None
  at=first or (k.get('finished') if h['state'] in ('live','failed') else k.get('claimed') or k.get('created'))
  out.append(dict(at=at,home=h.get('label') or d,state=h['state'],revision=max(revs),live_revision=h.get('live_revision'),recovery=h.get('recovery'),
   task=(h.get('task') or {}).get('id')))
 return out

def _attempt_view(c,t,h,a,now):
 dur=(h['finished']-h['claimed']) if h['finished'] and h['claimed'] else (now-h['claimed'] if h['claimed'] and h['status']=='claimed' else None)
 revs=_tagged_saves(c,t['project'],h)
 live=c.execute('SELECT text FROM board_live WHERE handoff=?',(h['id'],)).fetchone()
 try: shots=c.execute('SELECT count(*) FROM board_shots WHERE task=? AND handoff=?',(t['id'],h['id'])).fetchone()[0]
 except Exception: shots=0
 from hubstore.board_pickup import _provider
 from hubstore.thinking import think_of
 return dict(handoff=h['id'],thinking=think_of(c,[h['id']]).get(h['id'],'set'),stage=(a or {}).get('stage') or '',agent=(a or {}).get('label') or _label(c,h['to_device'] or ''),model=_model_of(c,h),
  provider=_provider(_model_of(c,h)),host=_label(c,h['claimed_by'] or h['to_device'] or ''),sent=h['created'],taken=h['claimed'],finished=h['finished'],
  seconds=round(dur,1) if dur is not None else None,status=h['status'],reply=_cut(redact(h['reply'] or h['detail'] or ''),600),
  revisions=[_rev_change(c,t['project'],r) for r in revs[:10]],output_tail=_cut(redact((live['text'] or '')[-WL_TAIL:]),WL_TAIL) if live else '',
  shots=shots)

def wl_outcome(c,t,deploys=None,whole=False):
 """{state, label, verification, deployment, reviewed, unresolved}: the work's outcome kept apart from where it is deployed. whole (1.275.0): without "partly done", which
 hubstore/work_sum.py adds when it is read, since that can change without the task."""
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
 elif not whole and (early or t['kind']=='product' and c.execute("SELECT 1 FROM board_tasks WHERE product=? AND status='cancelled'",(t['id'],)).fetchone()): state='partial'
 elif v and v['checked_verdict']=='verified' and not v.get('stale'): state='verified'
 else: state='unverified'
 deploys=deploys if deploys is not None else []
 dstates={d['state'] for d in deploys}
 rolled=any((d.get('recovery') or {}).get('state') in ('confirmed','none') for d in deploys) or any(wl_kind(e)=='rollback' for e in ev)
 dep='none' if not deploys else 'live' if dstates=={'live'} else 'rolled_back' if 'failed' in dstates and rolled else 'failed' if 'failed' in dstates else 'waiting'
 labels=dict(waiting='Not finished yet',partial='Partly done',failed='Failed or stopped',closed_by_hand='Closed by hand',unverified='Done, not verified',verified='Done and verified')
 return dict(state=state,label=labels[state],verification=(v or {}).get('verdict'),deployment=dep,reviewed=reviewed,unresolved=[dict(claim=f['claim'],evidence=f['evidence']) for f in unresolved[:10]],
  closed_by=(v or {}).get('closed_by'))

def work_log_task(device_id='web',id: str=''):
 """The whole history of one board task or item, in order: dispatch, pickup, provider switches, each attempt (agent, model, host, how long,
 the revisions it saved and what each changed, its output's tail, screenshots), the checks of its claims, review and fixes, approvals,
 deployment and recovery, with its outcome apart from its deployment. Each event says its kind; results name their exact revision. Only for
 a key that may read the task's project."""
 from hubstore import board
 from hubstore.board_verify import bv_said
 view=board.board_task_get(device_id,id)   # the board's own access check (a key sees the projects it may read)
 now=time.time()
 with connect() as c:
  t=c.execute('SELECT * FROM board_tasks WHERE id=?',(id,)).fetchone()
  attempts_meta={r['handoff']:dict(r) for r in c.execute('SELECT * FROM board_attempts WHERE task=? ORDER BY id',(id,))}
  attempts=[_attempt_view(c,t,h,attempts_meta.get(h['id']),now) for h in _handoff_rows(c,t)]
  revs=sorted({r['revision'] for a in attempts for r in a['revisions']})
  deploys=_deploy_of(c,t['project'],revs)
  outcome=wl_outcome(c,t,deploys)
  events=[dict(at=e['at'],kind=wl_kind(e['text']),text=redact(bv_said(c,e['text']))) for e in c.execute('SELECT at,text FROM board_events WHERE task=? ORDER BY id',(id,))]
  for a in attempts:
   who=' · '.join(x for x in (a['agent'],a['model'],a['host'] and 'on '+a['host']) if x)
   if a['taken']: events.append(dict(at=a['taken'],kind='pickup',text=f"Taken: {who}",handoff=a['handoff']))
   if a['finished']: events.append(dict(at=a['finished'],kind='attempt',text=f"Attempt {a['status']}"+(f" after {round(a['seconds']/60,1)} min" if a['seconds'] else '')+f": {who}",handoff=a['handoff']))
   for r in a['revisions']:
    if r.get('kept'): events.append(dict(at=r['at'],kind='save',text=f"Saved revision {r['revision']}: {r['counts'][0]} added, {r['counts'][1]} removed, {r['counts'][2]} changed",revision=r['revision'],handoff=a['handoff']))
  from hubstore.board_verify import bv_history
  checks=bv_history(c,id)
  for v in checks: events.append(dict(at=v['at'],kind='check',text=f"Claims checked: {v['checked_verdict']}"+(f" (stale: {v['stale_why']})" if v['stale'] else ''),candidate=v['candidate']))
  for d in deploys:
   events.append(dict(at=d['at'] or max((e['at'] or 0 for e in events),default=now),kind='deploy',text=f"Revision {d['revision']} on {d['home']}: {d['state']}"+(f"; recovery {d['recovery']['state']}" if d.get('recovery') else ''),revision=d['revision']))
  if t['status'] in ('done','cancelled') and not any(e['kind']=='close' for e in events):
   events.append(dict(at=t['finished'] or t['updated'],kind='close',text=('Cancelled' if t['status']=='cancelled' else 'Done')+': '+outcome['label'].lower()))
  events.sort(key=lambda e:(e['at'] or 0))
  kids=c.execute('SELECT * FROM board_tasks WHERE product=? ORDER BY created',(id,)).fetchall() if t['kind']=='product' else []; ks=ReadSets(c).know([k['id'] for k in kids])
  kids=[dict(id=k['id'],title=k['title'],status=k['status'],outcome=wl_outcome(ks,k)['state']) for k in kids]
  try:
   from hubstore.acceptance import ac_status
   acceptance=ac_status(c,t)   # 1.163.0: what done means, against the candidate
  except Exception: acceptance=None
 return dict(id=id,title=view['title'],project=view['project'],kind=view['kind'],status=view['status'],outcome=outcome,attempts=attempts,revisions=revs,
  deploys=deploys,checks=checks[:5],events=events,tasks=kids,kinds=sorted({e['kind'] for e in events}),acceptance=acceptance,assumed=view.get('assumed') or [],take_out=view.get('take_out'))   # take_out: 1.271.0 (hubstore/take_out.py); assumed: 1.264.0 (hubstore/board_assumed.py)

# ---- search, filters, export --------------------------------------------------------------------------------------------------------------
FILTER_KEYS=('since','until','project_id','file','agent','provider','model','outcome','failure','text','kind')
def _clean_filters(f):
 out={}
 for k,v in (f or {}).items():
  if k not in FILTER_KEYS or v in (None,''): continue
  if k in ('since','until'):
   if isinstance(v,bool) or not isinstance(v,(int,float)): raise ValueError(f'{k} is a time in seconds since 1970')
  elif not isinstance(v,str) or len(v)>200: raise ValueError(f'{k} is text of up to 200 characters')
  if k=='outcome' and v not in WL_OUTCOMES: raise ValueError('outcome is one of: '+', '.join(WL_OUTCOMES))
  if k=='kind' and v not in ('task','product'): raise ValueError('kind is task or product')
  out[k]=v
 return out

def _rows(device_id,c,f):
 from hubstore import board
 where,args=board._scope(device_id,c,f.get('project_id',''))
 since=f.get('since') or time.time()-90*86400; until=f.get('until') or time.time()+60
 kind=f.get('kind')
 return c.execute(f"SELECT t.id AS id,t.title AS title,t.kind AS kind,t.status AS status,t.updated AS updated{',t.detail AS detail,t.result AS result' if f.get('text') else ''},{WS_COLS} FROM board_tasks t LEFT JOIN wl_sums s ON s.task=t.id WHERE COALESCE(finished,updated)>=? AND created<=?{' AND kind=?' if kind else ''}{where} ORDER BY COALESCE(finished,updated) DESC LIMIT ?",
  (since,until,*([kind] if kind else []),*args,WL_SCAN)).fetchall()

def _model_of(c,h,known=None):
 """The model a hand-off ran with: the one asked for, else (any model was fine) the one its computer reported using most (the cost ledger's
 reports, hub 1.258.1); '' when neither is known."""
 if h['model']: return h['model']
 if known is not None: return known.get(h['id'],'')   # 1.275.0: read for a whole page (hubstore/work_sum.py)
 r=c.execute("SELECT r.model FROM cl_reports r JOIN cl_attempts a ON a.id=r.attempt WHERE a.handoff=? AND r.model<>'' GROUP BY r.model ORDER BY sum(r.output) DESC,r.model LIMIT 1",(h['id'],)).fetchone()
 return r[0] if r else ''
def _one_spelling(models):
 """Claude-Opus-5-5 and claude-opus-5-5 are one model: {the name in small letters: the name to show}."""
 return {m.lower():m for m in sorted(models)}   # small letters sort last, so they win
def _summary(c,t,known=None):
 hs=_handoff_rows(c,t,HAND_COLS)
 from hubstore.board_pickup import _provider
 models=sorted(_one_spelling({_model_of(c,h,known) for h in hs}-{''}).values()); hosts=sorted({_label(c,h['claimed_by']) for h in hs if h['claimed_by']})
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
 with connect() as c:   # 1.275.0: which ones, by what is kept of each (hubstore/work_sum.py); then only the page is worked out
  rows=_rows(device_id,c,f); fits=_fitting(c,rows,f); page=[t['id'] for t in fits[offset:offset+limit]]; out=_summaries(c,page)
 return dict(filters=f,total=len(fits),offset=offset,items=out)
def _summaries(c,ids):
 """_summary of these tasks, in their order, read in sets."""
 if not ids: return []
 by={t['id']:t for t in c.execute(f"SELECT * FROM board_tasks WHERE id IN ({','.join('?'*len(ids))})",ids)}; rows=[by[i] for i in ids if i in by]; c=ws_sets(c,rows)
 known=ws_models(c,[h['id'] for t in rows for h in _handoff_rows(c,t,HAND_COLS) if not h['model']]); c.know([h['claimed_by'] for t in rows for h in _handoff_rows(c,t,HAND_COLS)])
 return [_summary(c,t,known) for t in rows]
def _fitting(c,rows,f):
 """The rows (_rows) that a search's filters let through, in their order: what _match says of each task's _summary, from what is kept."""
 if f.get('text'): low=f['text'].lower(); rows=[t for t in rows if low in ' '.join((t['title'],t['detail'] or '',t['result'] or '')).lower()]
 if not rows or not any(f.get(k) for k in ('outcome','model','provider','agent','file','failure')): return rows
 from hubstore.board_pickup import _provider
 kept=ws_read(c,rows); low=lambda k: f[k].lower()
 if f.get('outcome'): part=ws_partial(c); rows=[t for t in rows if ws_state(t,kept[t['id']],part)==f['outcome']]
 if f.get('model'): x=low('model'); rows=[t for t in rows if any(x in m.lower() for m in kept[t['id']]['models'])]
 if f.get('provider'): x=low('provider'); rows=[t for t in rows if any(x==(_provider(m) or '').lower() for m in kept[t['id']]['models'] if _provider(m))]
 if f.get('agent'):
  x=low('agent'); names={}
  def said(key):
   if key not in names: names[key]=(_label(c,key) or '').lower()
   return names[key]
  rows=[t for t in rows if any(x in a.lower() for a in kept[t['id']]['agents']) or any(x in said(h) for h in kept[t['id']]['hosts'])]
 if f.get('file'): x=low('file'); files=ws_files(c,rows); rows=[t for t in rows if any(x in (p or '').lower() for p in files.get(t['id'],()))]
 if f.get('failure'): x=low('failure'); told=ws_failures(c,rows,kept); rows=[t for t in rows if x in _cut(redact(told.get(t['id'],'')),300).lower() or x==kept[t['id']]['cause'].lower()]
 return rows

def _owner(device_id): return device_id or 'web'
def work_log_filter_save(device_id='web',name: str='',filters: dict | None=None):
 """Save a search's filters under a name (yours alone: the key or the portal that saved it). Saving a name again replaces it."""
 if not isinstance(name,str) or not name.strip() or len(name)>80: raise ValueError('name is 1 to 80 characters')
 f=_clean_filters(filters or {})
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  old=c.execute('SELECT id FROM work_log_filters WHERE owner=? AND name=?',(_owner(device_id),name.strip())).fetchone()
  if old: c.execute('UPDATE work_log_filters SET filters=? WHERE id=?',(json.dumps(f,sort_keys=True),old['id'])); id=old['id']
  else:
   if c.execute('SELECT count(*) FROM work_log_filters WHERE owner=?',(_owner(device_id),)).fetchone()[0]>=WL_FILTERS_MAX: raise ValueError(f'At most {WL_FILTERS_MAX} saved filters: remove one first')
   id='wf_'+secrets.token_hex(6)
   c.execute('INSERT INTO work_log_filters(id,owner,name,filters,created) VALUES(?,?,?,?,?)',(id,_owner(device_id),name.strip(),json.dumps(f,sort_keys=True),time.time()))
 return dict(id=id,name=name.strip(),filters=f)
def work_log_filters(device_id='web'):
 """Your saved Work Log filters."""
 with connect() as c:
  return [dict(id=r['id'],name=r['name'],filters=json.loads(r['filters']),created=r['created']) for r in c.execute('SELECT * FROM work_log_filters WHERE owner=? ORDER BY name',(_owner(device_id),))]
def work_log_filter_remove(device_id='web',id: str=''):
 """Remove one of your saved filters."""
 with connect() as c:
  if not c.execute('DELETE FROM work_log_filters WHERE id=? AND owner=?',(id,_owner(device_id))).rowcount: raise ValueError('No such saved filter of yours')
 return dict(removed=id)

EXPORT_COLS=('id','title','project','kind','status','outcome','verification','reviewed','models','agents','hosts','tries','fixes','cause','failure','created','finished','assumed')
def _cell(v):
 if isinstance(v,list): v=', '.join(map(str,v))
 v='' if v is None else str(v)
 return "'"+v if v[:1] in ('=','+','-','@') else v   # a spreadsheet never runs a cell as a formula
def work_log_export(device_id='web',format: str='md',filters: dict | None=None,limit: int=WL_PAGE_MAX):
 """The search's results as Markdown (md), JSON or CSV text, with the same filters and permissions as work_log_search."""
 if format not in ('md','json','csv'): raise ValueError('format is md, json or csv')
 got=work_log_search(device_id,filters,0,limit)
 rows=got['items']
 from hubstore.board_assumed import assumed_view
 with connect() as c:   # 1.264.0: what its agent took for granted, with what was said to it
  c=ReadSets(c).know([r['id'] for r in rows])
  for r in rows: r['assumed']=[dict(text=a['text'],answer=a['state'],said=a['said']) for a in assumed_view(c,r['id'])]
 say=lambda a: a['text']+({'right':' (right)','wrong':f" (wrong: {a['said']})",'rule':' (kept as a rule)'}.get(a['answer'],''))
 if format=='json': text=json.dumps(dict(filters=got['filters'],total=got['total'],items=rows),indent=1,default=str)
 elif format=='csv':
  buf=io.StringIO(); w=csv.writer(buf); w.writerow(EXPORT_COLS)
  for r in rows: w.writerow([_cell([say(a) for a in r['assumed']] if k=='assumed' else r.get(k)) for k in EXPORT_COLS])
  text=buf.getvalue()
 else:
  esc=lambda v:_cell(v).replace('|','/').replace('\n',' ')
  lines=['# Work Log','',f"{got['total']} matching ({len(rows)} shown). Filters: "+(', '.join(f'{k}={v}' for k,v in got['filters'].items()) or 'none'),'',
   '| Task | Project | Outcome | Verified | Models | Failure |','|---|---|---|---|---|---|']
  lines+=[f"| {esc(r['title'])} | {esc(r['project'])} | {esc(r['outcome'])} | {esc(r['verification'] or '')} | {esc(r['models'])} | {esc(_cut(r['failure'],80))} |" for r in rows]
  told=[r for r in rows if r['assumed']]
  if told: lines+=['','## What the agents assumed','']+[f"- {esc(r['title'])}: {esc(say(a))}" for r in told for a in r['assumed']]
  text='\n'.join(lines)+'\n'
 return dict(format=format,total=got['total'],rows=len(rows),text=text)

# ---- the daily list -------------------------------------------------------------------------------------------------------------------------
def wl_daily(c,since,now,scope=('',[])):
 where,args=scope
 from hubstore.approvals import deploys_held_count
 approvals=deploys_held_count(c,where,args)   # the same project scope as the board's
 try: approvals+=c.execute(f"SELECT count(*) FROM change_proposals WHERE state='open'{where}",args).fetchone()[0]
 except Exception: pass
 stalled=[dict(id=r['id'],kind=r['kind'],title=r['title'])
  for r in c.execute(f'SELECT a.task AS id,a.kind,t.title FROM board_pickup_alerts a JOIN board_tasks t ON t.id=a.task WHERE a.at>=?{where.replace("project","t.project")}',(since,*args))]
 rows=c.execute(f"SELECT * FROM board_tasks WHERE updated>=?{where}",(since,*args)).fetchall()
 failing=[dict(id=t['id'],title=t['title'],why=_cut(t['note'] or '',160)) for t in rows if t['status']=='needs_you']
 texts={}
 for r in c.execute(f'SELECT f.text,f.task FROM board_failures f JOIN board_tasks t ON t.id=f.task WHERE f.at>=?{where.replace("project","t.project")}',(since,*args)):
  key=' '.join(re.sub(r'[\d\W]+',' ',(r['text'] or '').lower()).split())[:80]
  texts.setdefault(key,[]).append(r['task'])
 repeated=[dict(reason=k,tasks=v) for k,v in texts.items() if k and len(v)>=2]
 from hubstore.board_verify import bv_view
 unchecked=[]; c=ReadSets(c).know([t['id'] for t in rows if t['status']=='done' and t['kind']=='task'])   # 1.275.0
 for t in rows:
  if t['status']!='done' or t['kind']!='task': continue
  v=bv_view(c,t['id'])
  if v and v['checked_verdict']=='mismatch': unchecked.append(dict(id=t['id'],title=t['title'],verdict='mismatch'))
 actions=[]
 if approvals: actions.append(f'Decide the {approvals} waiting in Settings, Approvals')
 if failing: actions.append(f'Look at the {len(failing)} board task'+('s' if len(failing)>1 else '')+' that need you')
 if repeated: actions.append('The same failure came back on several tasks: '+repeated[0]['reason'][:80]+'; fix its cause once')
 if stalled: actions.append(f'{len(stalled)} piece'+('s' if len(stalled)>1 else '')+' of work went quiet or was not picked up: check the computers')
 if unchecked: actions.append(f'{len(unchecked)} finished task'+('s' if len(unchecked)>1 else '')+' closed with claims that did not match what was saved')
 return dict(since=since,approvals=approvals,stalled=stalled[:20],needs_you=failing[:20],repeated_failures=repeated[:10],mismatched=unchecked[:20],actions=actions)

def work_log_daily(device_id='web',hours: int=24):
 """The day's list: what waits for approval, work that went quiet or was not picked up, tasks that need you, failures that came back on
 several tasks, finished work whose claims did not match, and the actions they suggest. hours: 1 to 168 (default 24)."""
 if isinstance(hours,bool) or not isinstance(hours,int) or not 1<=hours<=168: raise ValueError('hours is 1 to 168')
 from hubstore import board
 now=time.time()
 with connect() as c: return wl_daily(c,now-hours*3600,now,board._scope(device_id,c,''))

# ---- performance ----------------------------------------------------------------------------------------------------------------------------
def _median(xs): return round(statistics.median(xs),1) if xs else None
def wl_went(t,hs,meta,ev,model):
 """What How work went counts of one task, as hubstore/work_sum.py keeps it (1.275.0): fx fixes, fl failures, iv times it needed you, fb take-overs, dp deployments; hs its hand-offs; w how
 long each piece of work waited and w2 how long it ran; and of the first one f its id, m its model in small letters, a the agent's label, c the computer's key."""
 work=[h for h in hs if (meta[h['id']]['stage'] if h['id'] in meta else 'work') in ('','work','fix')] or hs; first=work[0] if work else None
 out=dict(fx=sum(1 for e in ev if 'FIX' in e),fl=sum(1 for e in ev if wl_kind(e)=='failure'),iv=sum(1 for e in ev if e.startswith('Needs you')),fb=sum(1 for e in ev if 'took over' in e or 'out of usage' in e),
  dp=sum(1 for e in ev if 'Deployment' in e or 'deploy' in e.lower() and 'approv' in e.lower()),h=[h['id'] for h in hs],
  w=[h['claimed']-h['created'] for h in work if h['claimed'] and h['created']],w2=[h['finished']-h['claimed'] for h in work if h['finished'] and h['claimed']])
 if first: out.update(f=first['id'],m=model(first).lower(),a=meta[first['id']]['label'] if first['id'] in meta else '',c=first['claimed_by'] or '')
 return out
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
 since=time.time()-days*86400; groups={}; names={}
 with connect() as c:
  where,args=board._scope(device_id,c,'')
  rows=c.execute(f"SELECT t.id AS id,t.kind AS kind,t.status AS status,t.updated AS updated,t.size AS size,t.created_by AS created_by,s.went AS went,{WS_COLS} FROM board_tasks t LEFT JOIN wl_sums s ON s.task=t.id WHERE t.kind='task' AND t.created>=?{where} ORDER BY t.created DESC LIMIT ?",(since,*args,WL_SCAN)).fetchall()
  rows.reverse(); kept=ws_read(c,rows,full=True)   # 1.275.0: the newest of the period where it has more than WL_SCAN (it took the oldest before), from what is kept of each (hubstore/work_sum.py)
  went={t['id']:kept[t['id']]['went'] or dict(h=[],w=[],w2=[],fx=0,fl=0,iv=0,fb=0,dp=0) for t in rows}
  hands=[h for w in went.values() for h in w['h']]; steps={}; runs={}; used={}
  if by=='thinking':
   steps=think_of(c,[w['f'] for w in went.values() if w.get('f')])
   for part in _pieces([t['id'] for t in rows]):   # about what it cost, from the cost ledger, for the tasks of which every run was reported; the rest is not known
    for r in c.execute(f"SELECT task,cost,unpriced FROM cl_attempts WHERE task IN ({','.join('?'*len(part))}) AND handoff NOT IN ('','api')",part): runs.setdefault(r['task'],[]).append(r)
  else:
   try:
    for part in _pieces(hands):
     for u in c.execute(f"SELECT session,input,output,cost FROM usage_tokens WHERE session IN ({','.join('?'*len(part))})",part): used.setdefault(u['session'],[]).append(u)
   except Exception: used={}   # usage reports keep no board session on this hub
  def said(key):
   if key not in names: names[key]=_label(c,key)
   return names[key]
  for t in rows:
   w=went[t['id']]; first=w.get('f')
   if by=='model': key=w.get('m') or '(not recorded)'   # 1.258.1: in small letters, one model is one row
   elif by=='provider': key=_provider(w.get('m') or '') or '(not recorded)'
   elif by=='agent': key=w.get('a') or '(not recorded)'
   elif by=='thinking': key=steps.get(first,'set') if first else '(not recorded)'   # 1.268.0: the step its first piece of work ran at
   elif by=='computer': key=said(w['c']) if w.get('c') else '(not recorded)'
   else: key=t['size']+(' '+t['created_by'] if t['created_by'] not in ('web','controller','') else '')
   g=groups.get(key)
   if g is None: g=groups[key]=dict(key=key,tasks=0,done=0,first_pass=0,corrections=0,interventions=0,retries=0,fallbacks=0,deployments=0,wait=[],run=[],tokens=0,cost=0.0,cost_kinds=set(),attempts=0,known=0)
   g['tasks']+=1
   if t['status']=='done':
    g['done']+=1
    if not w['fx'] and not w['fl']: g['first_pass']+=1
   g['corrections']+=w['fx']; g['retries']+=w['fl']; g['interventions']+=w['iv']; g['fallbacks']+=w['fb']; g['deployments']+=w['dp']; g['wait']+=w['w']; g['run']+=w['w2']
   if by=='thinking':
    mine=runs.get(t['id'],()); g['attempts']+=len(w['h'])
    if mine and len(mine)>=len(w['h']) and all(x['cost'] is not None and not x['unpriced'] for x in mine): g['known']+=1; g['cost']+=sum(x['cost'] for x in mine)
    continue
   for h in w['h']:
    for u in used.get(h,()):
     g['tokens']+=int(u['input'] or 0)+int(u['output'] or 0)
     if u['cost'] is not None: g['cost']+=float(u['cost']); g['cost_kinds'].add('reported')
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

# ---- readable history (Work Log P1) ---------------------------------------------------------------------------------------------------------
# Seven worker saves at r773-790 were titled only "worker_<hand-off> edits". History now shows the board task's title and what changed, keeps
# the worker's id in the details, and marks the hub's automated start page saves so the portal folds them (every revision stays reachable).
WL_GENERIC=re.compile(r'^(?:worker_([0-9a-f]{6,40}) edits|Changes from a task run that could not save them itself.*)$')
def wl_title(task_title,added=(),removed=(),changed=(),most=200):
 """A readable one-line title for a worker's save: the task's title, then what changed."""
 bits=[]; names=[p.rsplit('/',1)[-1] for paths in (changed,added,removed) for p in paths]
 short=lambda p: p if names.count(p.rsplit('/',1)[-1])>1 else p.rsplit('/',1)[-1]   # 1.258.1: two README.md of different folders are told apart
 for verb,paths in (('changed',changed),('added',added),('removed',removed)):
  paths=list(paths)
  if paths: bits.append(verb+' '+', '.join(short(p) for p in paths[:3])+(f' and {len(paths)-3} more' if len(paths)>3 else ''))
 return _cut(' '.join((task_title or 'Board task').split())+(': '+'; '.join(bits) if bits else ''),most)

def _task_of_handoff(c,handoff):
 for q in ('SELECT task FROM board_attempts WHERE handoff=? ORDER BY id DESC LIMIT 1','SELECT id FROM board_tasks WHERE handoff=? LIMIT 1',
           'SELECT task FROM board_timings WHERE handoff=? LIMIT 1','SELECT task FROM board_verify WHERE handoff=? LIMIT 1'):
  try: r=c.execute(q,(handoff,)).fetchone()
  except Exception: r=None
  if r and r[0]:
   t=c.execute('SELECT id,title FROM board_tasks WHERE id=?',(r[0],)).fetchone()
   if t: return t
 return None

def wl_readable_history(c,project_id,history):
 """For get_project's history list: `readable` (title, worker, task) on a worker save with a generic title, and automated='start_page' on the
 hub's own start page saves."""
 for h in history:
  m=h.get('metadata') or {}; summary=str(m.get('summary') or '')
  if str(m.get('event_id') or '').startswith('start-page-') or (m.get('device')=='AI Hub' and summary.startswith('Start page:')):
   h['automated']='start_page'; continue
  g=WL_GENERIC.match(summary.strip())
  ev=str(m.get('event_id') or '')
  hid=(g.group(1) if g and g.group(1) else ev[5:] if ev.startswith('task-') else ev[7:].split('/',1)[0] if ev.startswith('worker-') else '')
  if not g or not hid or h.get('pruned'): continue
  t=_task_of_handoff(c,hid)
  ch=_rev_change(c,project_id,h['revision'])
  if not t and not ch.get('kept'): continue
  h['readable']=dict(title=wl_title(t['title'] if t else '',ch.get('added',()),ch.get('removed',()),ch.get('changed',())),worker=summary.strip()[:120],
   handoff=hid,task=t['id'] if t else None)
