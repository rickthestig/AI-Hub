"""Work Log operations (hub 1.155.0; Work Log P1, "project context and lessons" and "preflight and operations"; docs/work-log.md).

- project_context_tidy: a read-only preview of tidying a project's living state. At r791 the hub's 41,046-byte state page was five times its
  8,000-byte target, 150 notes waited and merging was off. The preview gives the page's size against its target and its biggest sections, the
  pending notes in batches (oldest first), the empty ones, the ones that still hold open actions (kept, never archived blind), and what the
  project's merge setting will do. Nothing changes: project_notes_merge does the merge, as before.
- board_lesson_groups: the lessons loop's offers and kept lessons grouped across projects when they say the same thing, each group with a
  link to every occurrence (lesson, project and the tasks it came from).
- board_preflight: before dispatch, what the work would need and who could take it now: the project's runtime profile and the ready workers
  that run it, with their CPUs, memory, load and image; agents out of usage or not listening; dependency issues; missing requirements.
- project_health: one project's running versions on each home, its checks before going live, stale documentation (README refresh and state
  page), backup readiness, unresolved reviews and claims, and the last verified rollback.

Every call reads only; plain SQL (SQLite and PostgreSQL)."""
import json, re, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import project
from hubstore.redact import redact

OPEN_ACTION=re.compile(r'(?im)^\s*(?:[-*]\s*\[ \]\s+.+|(?:todo|blockers?|next(?: steps?)?|open)\s*:\s*(?!\s)(?!none\b|nothing\b|-\s*$).{3,})$')   # (?!\s): "Blockers: none" is settled (1.161.0)
TIDY_BATCH_MAX=50

def _sections(text):
 """[(heading, bytes)] of a Markdown page, biggest first."""
 out=[]; head='(top)'; size=0
 for line in text.splitlines(keepends=True):
  if line.startswith('## '):
   out.append((head,size)); head=line[3:].strip()[:80]; size=0
  size+=len(line.encode('utf-8'))
 out.append((head,size))
 return sorted([x for x in out if x[1]],key=lambda x:-x[1])

def project_context_tidy(project_id: str,batch: int=25):
 """Admin: a preview of tidying the project's living state (nothing changes). Returns the state page's size against its target (over_by), its
 biggest sections, the pending notes in batches of `batch` (1 to 50, oldest first), the empty notes, the notes that still hold open actions
 (unchecked boxes, TODO, Blockers or Next lines: these stay out of an archive batch until settled), and what the merge setting does: off waits
 for Merge notes (project_notes_merge), on_save and on_deploy merge by themselves."""
 if isinstance(batch,bool) or not isinstance(batch,int) or not 1<=batch<=TIDY_BATCH_MAX: raise ValueError(f'batch is 1 to {TIDY_BATCH_MAX}')
 from hubstore import project_state as ps
 with connect() as c:
  p=project(c,project_id)
  cfg=ps._settings(c,project_id)
  r=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,p['revision'])).fetchone()
  manifest=json.loads(r[0]) if r else {}
  page=ps._text(c,manifest.get(cfg['state_file'])) or ''
  notes=ps._notes(cfg,manifest)
  empty,actions,ready=[],[],[]
  for path in notes:
   text=ps._text(c,manifest[path])
   if text is None: continue
   if not text.strip(): empty.append(path); continue
   found=[_cut(redact(m.group(0).strip()),160) for m in OPEN_ACTION.finditer(text)][:5]
   if found: actions.append(dict(path=path,lines=found))
   else: ready.append(path)
 size=len(page.encode('utf-8')); limit=cfg['state_limit']
 merge=cfg['merge']
 words={'off':'Merging is off: nothing is archived until someone presses Merge notes (project_notes_merge), which merges up to 50 notes at a time.',
  'on_save':'Notes merge right after a save that leaves notes (up to 50 at a time).',
  'on_deploy':'Notes merge once the home computer reports the revision applied (up to 50 at a time).',
  'tidy':'The docs tidy themselves: finished notes become one line each once enough of them wait, and what they leave open is kept.'}.get(merge,'')
 advice=[]
 if size>limit: advice.append(f"{cfg['state_file']} is {size:,} bytes, {size-limit:,} over its {limit:,}-byte target: move finished rows to the plan archive, starting with the biggest sections")
 if empty: advice.append(f"{len(empty)} empty note{'s' if len(empty)>1 else ''} can be removed")
 if actions: advice.append(f"{len(actions)} note{'s' if len(actions)>1 else ''} still hold open actions: settle or carry them over before archiving")
 if ready and merge=='off': advice.append(f'{len(ready)} notes are ready to merge, and merging is off')
 if merge!='tidy' and len(notes)>10: advice.append('Let the docs tidy themselves (Settings of the project, Merge pending notes): each note becomes one line and what it leaves open is kept')
 return dict(project=project_id,state_file=cfg['state_file'],state_bytes=size,state_limit=limit,over_by=max(0,size-limit),
  sections=[dict(heading=h,bytes=b) for h,b in _sections(page)[:8]],notes_dir=cfg['notes_dir'],notes_total=len(notes),
  batches=[ready[i:i+batch] for i in range(0,len(ready),batch)],empty=empty,open_actions=actions,merge=merge,merge_words=words,advice=advice)

def board_lesson_groups(state: str='all',project_id: str=''):
 """Admin: the lessons loop's lessons grouped when they say the same thing (in any project): each group's wording, how often reviews asked for
 it in all, and every occurrence with its project and the tasks it came from, so one fix can settle them all. state: offered, accepted,
 declined, expired or all."""
 if state not in ('offered','accepted','declined','expired','all'): raise ValueError('state is offered, accepted, declined, expired or all')
 if not isinstance(project_id,str): raise ValueError('project_id is text')
 from hubstore.lessons import LS_SIMILAR, _similar, _pname
 with connect() as c:
  sql='SELECT * FROM board_lessons'+(' WHERE state=?' if state!='all' else '')+' ORDER BY last DESC LIMIT 500'
  rows=[dict(r) for r in c.execute(sql,(state,) if state!='all' else ())]
  if project_id: keep={r['id'] for r in rows if r['project']==project_id}
  groups=[]
  for r in rows:
   w=set(json.loads(r['words'] or '[]'))
   g=next((g for g in groups if _similar(w,g['words'])>=LS_SIMILAR),None)
   if not g: g=dict(words=w,members=[]); groups.append(g)
   g['members'].append(r)
  out=[]
  for g in groups:
   ms=g['members']
   if project_id and not any(m['id'] in keep for m in ms): continue
   out.append(dict(name=ms[0]['name'],text=ms[0]['text'],seen=sum(m['seen'] for m in ms),again=sum(m['again'] for m in ms),duplicates=len(ms)>1,
    occurrences=[dict(id=m['id'],project=m['project'],project_name=_pname(c,m['project']),state=m['state'],seen=m['seen'],
     tasks=[e.get('task') for e in json.loads(m['examples'] or '[]') if e.get('task')][:5]) for m in ms]))
 out.sort(key=lambda g:(not g['duplicates'],-g['seen']))
 return dict(groups=out,duplicate_groups=sum(1 for g in out if g['duplicates']))

NOT_READY=dict(stale='the hub has not heard from it for a while',unavailable='Docker does not answer there')   # 1.307.0: what a computer reports, in words
def board_preflight(project_id: str='',size: str='small'):
 """Admin: before work is handed out, what it needs and who could take it now. For the project (or work with no project): its runtime
 profile and whether board work runs in containers, the ready workers that run that profile with their CPUs, memory, load, image and
 models, and why the others cannot (not ready, busy, an old image); the board's agents that cannot take work now and why (not listening, out
 of usage, at their limit); dependency issues the tracker found; and `missing`, the requirements nothing meets now. size: small or big.
 Hub 1.307.0: `held` is what keeps the board from handing out anything there now ({why, where}: the stop switch, the board switched off, a pause,
 the project's policy or a cap), or null; it is the first of `missing`."""
 if size not in ('small','big'): raise ValueError('size is small or big')
 from hubstore import board, environments, worker_status
 now=time.time()
 with connect() as c:
  if project_id: project(c,project_id)
  env=environments.describe(c,project_id) if project_id else None
  profile=(env or {}).get('profile') or ''
  containers=bool(env and env.get('active'))
  hosts=[]
  for row in worker_status.snapshot(c,now):
   rep=dict(row)
   ok=rep.get('ready') and (not containers or profile in (rep.get('profiles') or []))
   why=[]
   if not rep.get('ready'): why.append(NOT_READY.get(rep.get('reason'),'not ready: '+str(rep.get('reason') or 'no reason given')))
   elif containers and profile not in (rep.get('profiles') or []): why.append(f'does not run the {profile} profile')
   if rep.get('load') is not None and rep['load']>=90: why.append(f"busy (load {rep['load']}%)")
   if (rep.get('memory_mb') or 0) and rep['memory_mb']<(4096 if size=='big' else 1024): why.append(f"little memory ({rep['memory_mb']} MB)")
   img=rep.get('worker_image') or {}
   if img and img.get('up_to_date') is False: why.append('its worker image is older than wanted')
   hosts.append(dict(label=rep.get('label') or 'Worker',eligible=bool(ok) and not why,why=why,cpus=rep.get('cpus'),memory_mb=rep.get('memory_mb'),
    load=rep.get('load'),profiles=rep.get('profiles') or [],models=rep.get('models') or [],age_s=rep.get('age')))
  deps=None
  if project_id:
   try:
    row=c.execute('SELECT outdated,vulnerable,issues,at FROM dep_checks WHERE project=? ORDER BY at DESC LIMIT 1',(project_id,)).fetchone()
    if row: deps=dict(row)
   except Exception: pass
  would=board.board_would(c,project_id,now)   # 1.307.0: by the board's own choice, so a paused project is not called ready
 held=dict(why=would['why'],where=would['where']) if would['where'] in ('stop','board','project') else None
 try: agents=list(board.board_agents().get('agents') or [])
 except Exception: agents=[]
 blocked=[dict(agent=' · '.join(x for x in (a.get('label') or a.get('agent'),a.get('model')) if x),why=a.get('why') or 'cannot take work now',
  usage_left=a.get('usage_left')) for a in agents if a.get('enabled') and not a.get('listening')]
 ready_agents=[a for a in agents if a.get('enabled') and a.get('listening')]
 missing=[held['why']] if held else []
 if containers and not any(h['eligible'] for h in hosts): missing.append(f'No ready worker runs the {profile} profile now')
 if agents and not ready_agents: missing.append('No agent on the board can take work now')
 if deps and deps.get('vulnerable'): missing.append(f"{deps['vulnerable']} dependenc{'y has' if deps['vulnerable']==1 else 'ies have'} known security issues")
 return dict(project=project_id or None,profile=profile or None,containers=containers,hosts=hosts,eligible=[h['label'] for h in hosts if h['eligible']],
  agents_ready=len(ready_agents),agents_blocked=blocked,dependencies=deps,held=held,missing=missing,ok=not missing)

def project_health(project_id: str):
 """Admin: one project's health in one place: each home's running revision against the latest and whether its last deploy failed, with
 the recovery it reported; the checks before going live on the newest checked revision; stale documentation (README refresh behind, state
 page over its target, notes waiting); backup readiness; board work waiting in review or needing you; finished work with claims that did
 not match; and the last verified rollback."""
 from hubstore import deploys
 now=time.time()
 out=dict(project=project_id)
 with connect() as c:
  p=project(c,project_id); latest=p['revision']; out['revision']=latest
  homes=[]
  for (d,) in c.execute('SELECT device FROM homes WHERE project=? ORDER BY device',(project_id,)).fetchall():
   try: h=deploys._home(c,project_id,d,latest)
   except Exception: continue
   homes.append(dict(home=h.get('label') or d,state=h['state'],live_revision=h.get('live_revision'),behind=latest-(h.get('live_revision') or 0),recovery=h.get('recovery')))
  out['homes']=homes
  try:
   r=c.execute('SELECT max(revision) FROM live_check_results WHERE project=?',(project_id,)).fetchone()
   if r and r[0]:
    rows=c.execute('SELECT name,state,detail FROM live_check_results WHERE project=? AND revision=?',(project_id,r[0])).fetchall()
    out['checks']=dict(revision=r[0],passed=sum(1 for x in rows if x['state']=='passed'),failed=[dict(name=x['name'],detail=_cut(x['detail'] or '',160)) for x in rows if x['state']=='failed'])
  except Exception: out['checks']=None
  out.setdefault('checks',None)
  tasks=c.execute("SELECT id,title,status FROM board_tasks WHERE project=? AND status IN ('review','needs_you')",(project_id,)).fetchall()
  out['reviews']=[dict(id=t['id'],title=t['title'],status=t['status']) for t in tasks][:20]
  mism=[]
  try:
   for t in c.execute("SELECT id,title FROM board_tasks WHERE project=? AND status='done' AND finished>=? ORDER BY finished DESC LIMIT 200",(project_id,now-30*86400)).fetchall():
    v=c.execute('SELECT verdict,stale FROM board_verify WHERE task=? ORDER BY id DESC LIMIT 1',(t['id'],)).fetchone()
    if v and v['verdict']=='mismatch' and not v['stale']: mism.append(dict(id=t['id'],title=t['title']))
  except Exception: pass
  out['unresolved_claims']=mism[:20]
 docs=[]
 try:
  from hubstore.readme_refresh import readme_refresh_get
  g=readme_refresh_get(project_id)
  if g.get('on') and g.get('refreshed_revision') is not None and latest-g['refreshed_revision']>5: docs.append(f"The README was last brought up to date at revision {g['refreshed_revision']}, {latest-g['refreshed_revision']} revisions ago")
 except Exception: pass
 try:
  tidy=project_context_tidy(project_id,TIDY_BATCH_MAX)
  if tidy['over_by']: docs.append(f"{tidy['state_file']} is {tidy['over_by']:,} bytes over its target")
  if tidy['notes_total']: docs.append(f"{tidy['notes_total']} pending notes wait"+(' (merging is off)' if tidy['merge']=='off' else ''))
 except Exception: pass
 out['documentation']=docs
 try:
  from hubstore.backups import backups_list, BACKUP_HOURS
  kept=backups_list(); newest=max((b['created'] for b in kept),default=None)
  out['backups']=dict(on=BACKUP_HOURS>0,kept=len(kept),newest=newest,stale=bool(BACKUP_HOURS>0 and (not newest or now-newest>BACKUP_HOURS*3600*2)))
 except Exception: out['backups']=None
 rolled=[h for h in out['homes'] if (h.get('recovery') or {}).get('state')]
 out['rollback']=dict(state=rolled[0]['recovery']['state'],detail=rolled[0]['recovery']['detail'],home=rolled[0]['home']) if rolled else None
 attention=[]
 for h in out['homes']:
  if h['state']=='failed': attention.append(f"The last deploy on {h['home']} failed"+(f"; recovery {h['recovery']['state']}" if h.get('recovery') else ''))
  elif h['behind']>0 and h['state'] not in ('waiting','deploying'): attention.append(f"{h['home']} runs revision {h['live_revision']}, {h['behind']} behind")
 if out['checks'] and out['checks']['failed']: attention.append(f"{len(out['checks']['failed'])} check(s) before going live failed on revision {out['checks']['revision']}")
 if out['reviews']: attention.append(f"{len(out['reviews'])} board task(s) wait in review or need you")
 if mism: attention.append(f"{len(mism)} finished task(s) closed with claims that did not match what was saved")
 attention+=docs
 if out['backups'] and out['backups']['stale']: attention.append('No recent backup')
 try:   # 1.165.0: release safeguards (hubstore/release_guard.py)
  from hubstore.release_guard import rg_health
  rel=rg_health(project_id); out['release']=rel; attention+=rel
 except Exception: out['release']=None
 out['attention']=attention; out['ok']=not attention
 return out
