"""Service recovery workspace (hub 1.188.0; INCIDENT of the roadmap's longer-term features, docs/orchestration-roadmap.md;
docs/incidents.md).

An incident brings together what is going wrong across services, from what the hub already sees, read-only:

- Signals: failed scheduled tests (the schedule's own runs), failed deploys on home computers, release safeguards that paused a project, and
  alerts sent in from outside (incident_alert: a monitor's message, kept as text). Alerts that say the same thing (the same project and text
  once numbers, ids and times are taken out) are one signal with a count.
- incident_scan groups the signals of the last hours into incidents: projects that use one another (the project graph and contract files)
  and fail together are one incident; an unrelated failure is another.
- Each incident shows, per project, the last known healthy revision (the newest that passed its observation, else the newest its own
  scheduled test passed on) and the revisions saved since. EVIDENCE (what was observed: a run that failed on a revision, a deploy that failed
  at a step) is kept apart from SUSPECTED CAUSES (inferences: a provider that fails upstream of the others, changes since the last healthy
  revision), each with why it is suspected. A suggested runbook orders the checks.
- Remediation is never automatic: incident_remediation_propose records a step (pause automation for a project, or bring back its last
  healthy revision as a new revision when that is known to be compatible), and only incident_remediation_approve, an owner's own act with a
  fresh sign-in, carries it out. Closing an incident takes a follow-up note, kept with the timeline for review.

New tables only; plain SQL."""
import hashlib, json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import project

IN_HOURS=(1,168); IN_TEXT=500; IN_KEEP=200
ACTIONS=('pause','restore')
_NOISE=re.compile(r'\b(?:\d+|[0-9a-f]{6,}|\d{4}-\d\d-\d\dT[\d:.]+Z?)\b',re.I)

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS in_signals(id TEXT PRIMARY KEY,project TEXT NOT NULL,kind TEXT NOT NULL,ref TEXT NOT NULL DEFAULT '',text TEXT NOT NULL,
  fp TEXT NOT NULL,count INTEGER NOT NULL DEFAULT 1,first REAL NOT NULL,last REAL NOT NULL,revision INTEGER,source TEXT NOT NULL DEFAULT '',incident TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS in_signals_fp ON in_signals(project,kind,fp);
 CREATE TABLE IF NOT EXISTS in_incidents(id TEXT PRIMARY KEY,state TEXT NOT NULL,projects TEXT NOT NULL,created REAL NOT NULL,updated REAL NOT NULL,
  closed REAL,follow_up TEXT NOT NULL DEFAULT '',closed_by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS in_remedies(id TEXT PRIMARY KEY,incident TEXT NOT NULL,project TEXT NOT NULL,action TEXT NOT NULL,revision INTEGER,
  state TEXT NOT NULL,why TEXT NOT NULL DEFAULT '',created REAL NOT NULL,by TEXT NOT NULL DEFAULT '',decided REAL,decided_by TEXT NOT NULL DEFAULT '',result TEXT NOT NULL DEFAULT '');
 ''')

def _fp(project_id,kind,text): return hashlib.sha256(f"{project_id}|{kind}|{_NOISE.sub('#',str(text).lower()).strip()}".encode()).hexdigest()[:20]
def _signal(c,project_id,kind,text,at,ref='',revision=None,source=''):
 """Add a signal, or count it on the open one it repeats. ref: what it came from (a run, task or release id), never added twice."""
 if ref and c.execute('SELECT 1 FROM in_signals WHERE ref=? AND kind=?',(ref,kind)).fetchone(): return None
 fp=_fp(project_id,kind,text)
 r=c.execute("SELECT id FROM in_signals WHERE project=? AND kind=? AND fp=? AND (incident='' OR incident IN (SELECT id FROM in_incidents WHERE state='open')) ORDER BY last DESC LIMIT 1",(project_id,kind,fp)).fetchone()
 if r:
  c.execute('UPDATE in_signals SET count=count+1,last=max(last,?),revision=coalesce(?,revision) WHERE id=?',(at,revision,r['id'])); return r['id']
 sid='sig_'+secrets.token_hex(6)
 c.execute('INSERT INTO in_signals(id,project,kind,ref,text,fp,first,last,revision,source) VALUES(?,?,?,?,?,?,?,?,?,?)',
           (sid,project_id,kind,ref,_cut(str(text),IN_TEXT),fp,at,at,revision,_cut(str(source),80)))
 return sid

def incident_alert(project_id: str,text: str,source: str='',at: float=0):
 """Admin: send in an alert from outside (a monitor's message) for a project. Kept as text; the same alert again counts on the first one."""
 if not isinstance(text,str) or not text.strip(): raise ValueError('text is the alert')
 from hubstore.redact import redact
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id)
  sid=_signal(c,project_id,'alert',redact(text.strip()),float(at or time.time()),source=source)
 return dict(signal=sid)

def _collect(c,since):
 """Read-only gathering of the hub's own failures since a time into signals."""
 for r in c.execute("SELECT id,project,revision,detail,finished FROM mt_runs WHERE state='failed' AND how IN ('schedule','missed_once','now') AND finished>=?",(since,)).fetchall():
  _signal(c,r['project'],'test',r['detail'] or 'scheduled test failed',r['finished'],ref=r['id'],revision=r['revision'],source='scheduled test')
 for r in c.execute("SELECT id,project,revision,result,finished FROM tasks WHERE kind='sync' AND status='failed' AND finished>=?",(since,)).fetchall():
  tail=' '.join(str(r['result'] or '').strip().splitlines()[-2:])
  _signal(c,r['project'],'deploy','deploy failed: '+tail,r['finished'],ref=r['id'],revision=r['revision'],source='home computer')
 try:
  for r in c.execute("SELECT project,revision,reason,updated FROM release_runs WHERE phase='paused' AND updated>=?",(since,)).fetchall():
   _signal(c,r['project'],'release','release safeguards paused: '+(r['reason'] or ''),r['updated'],ref=f"{r['project']}@{r['revision']}",revision=r['revision'],source='release safeguards')
 except Exception: pass

def _links(c,pids):
 """{project: set of projects it uses} among pids, from the graph and contract files."""
 from hubstore.contracts import _consumers
 uses={p:set() for p in pids}
 for p in pids:
  try:
   for cid,_n,_h in _consumers(c,p,''):
    if cid in uses and cid!=p: uses[cid].add(p)
  except Exception: pass
 return uses

def incident_scan(hours: int=24):
 """Admin: gather the last `hours` (1 to 168) of failures and alerts into incidents: projects that use one another and fail together are one
 incident. Read-only towards the projects: it changes nothing in them. Returns the open incidents."""
 if not isinstance(hours,int) or isinstance(hours,bool) or not IN_HOURS[0]<=hours<=IN_HOURS[1]: raise ValueError('hours is 1 to 168')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _collect(c,now-hours*3600)
  loose=c.execute("SELECT id,project FROM in_signals WHERE incident='' AND last>=?",(now-hours*3600,)).fetchall()
  pids=sorted({r['project'] for r in loose})
  openinc={r['id']:set(json.loads(r['projects'])) for r in c.execute("SELECT id,projects FROM in_incidents WHERE state='open'")}
  allp=sorted(set(pids)|set().union(*openinc.values()) if openinc else set(pids))
  uses=_links(c,allp)
  parent={p:p for p in allp}
  def find(x):
   while parent[x]!=x: parent[x]=parent[parent[x]]; x=parent[x]
   return x
  for p,us in uses.items():
   for u in us: parent[find(p)]=find(u)
  for iid,ps in openinc.items():
   ps=[p for p in ps if p in parent]
   for p in ps[1:]: parent[find(p)]=find(ps[0])
  groups={}
  for p in pids: groups.setdefault(find(p),set()).add(p)
  for root,ps in groups.items():
   iid=next((i for i,ops in openinc.items() if any(find(p)==root for p in ops)),None)
   if not iid:
    iid='inc_'+secrets.token_hex(5)
    c.execute('INSERT INTO in_incidents(id,state,projects,created,updated) VALUES(?,?,?,?,?)',(iid,'open',json.dumps(sorted(ps)),now,now)); openinc[iid]=set(ps)
   else:
    openinc[iid]|=ps
    c.execute('UPDATE in_incidents SET projects=?,updated=? WHERE id=?',(json.dumps(sorted(openinc[iid])),now,iid))
   for r in loose:
    if r['project'] in ps: c.execute('UPDATE in_signals SET incident=? WHERE id=?',(iid,r['id']))
 return dict(incidents=[incident_get(i) for i in sorted(openinc)])

def _healthy(c,pid):
 r=c.execute('SELECT max(revision) FROM release_good WHERE project=?',(pid,)).fetchone()
 if r and r[0]: return r[0],'passed its observation after going live'
 r=c.execute("SELECT max(revision) FROM mt_runs WHERE project=? AND state='passed' AND how IN ('schedule','missed_once','now')",(pid,)).fetchone()
 if r and r[0]: return r[0],'its scheduled test passed on it'
 return None,'no healthy revision is known'

def incident_get(id: str):
 """Admin: one incident: its projects with their signals (duplicates counted), last known healthy revision and the changes since, the
 evidence and the suspected causes kept apart, a suggested runbook, the proposed and decided remediation steps, and the timeline."""
 with connect() as c:
  inc=c.execute('SELECT * FROM in_incidents WHERE id=?',(id,)).fetchone()
  if not inc: raise ValueError('No such incident')
  pids=json.loads(inc['projects'])
  sigs=[dict(r) for r in c.execute('SELECT * FROM in_signals WHERE incident=? ORDER BY first',(id,))]
  uses=_links(c,pids)
  projects=[]; evidence=[]; suspected=[]; timeline=[]
  failing=sorted({s['project'] for s in sigs})
  for p in pids:
   try: pr=project(c,p)
   except ValueError: continue
   good,how=_healthy(c,p)
   since=[dict(revision=r['revision'],at=r['created'],summary=_cut(str((json.loads(r['metadata']) or {}).get('summary') or ''),120))
          for r in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? AND revision>? ORDER BY revision',(p,good or 0)).fetchall()][-10:] if good else []
   mine=[s for s in sigs if s['project']==p]
   projects.append(dict(project=p,name=pr['name'],revision=pr['revision'],healthy=good,healthy_how=how,changes_since=since,uses=sorted(uses.get(p,())),
                        signals=[dict(kind=s['kind'],text=s['text'],count=s['count'],revision=s['revision'],source=s['source'],first=s['first'],last=s['last']) for s in mine]))
   for s in mine:
    evidence.append(dict(project=pr['name'],what=f"{s['source'] or s['kind']}: {s['text']}"+(f" (revision {s['revision']})" if s['revision'] else '')+(f", {s['count']} times" if s['count']>1 else ''),at=s['first']))
    timeline.append(dict(at=s['first'],what=f"{pr['name']}: {s['kind']} {s['text'][:120]}"))
   for ch in since: timeline.append(dict(at=ch['at'],what=f"{pr['name']}: revision {ch['revision']} saved ({ch['summary']})"))
   upstream=[u for u in uses.get(p,()) if u in failing]
   if upstream and p in failing:
    suspected.append(dict(project=pr['name'],cause=f"its provider {', '.join(_name(c,u) for u in upstream)} fails too",why='a provider failing upstream often explains its users failing; check the provider first'))
   if p in failing and since:
    suspected.append(dict(project=pr['name'],cause=f"a change since revision {good}: revisions {', '.join(str(x['revision']) for x in since)}",why=f'revision {good} was healthy ({how})'))
   if p in failing and not good:
    suspected.append(dict(project=pr['name'],cause='unknown',why='no healthy revision is known to compare with'))
  roots=[x for x in projects if x['project'] in failing and not any(u in failing for u in x['uses'])]
  runbook=[f"Look at {x['name']} first: it fails and uses nothing else that fails." for x in roots]
  runbook+=[f"Compare {x['name']} revision {x['revision']} with its healthy revision {x['healthy']} (Work Log, diff)." for x in projects if x['healthy'] and x['project'] in failing and x['healthy']!=x['revision']]
  runbook+=['If the cause is a change, propose bringing back the healthy revision; if not known, propose pausing automation while you look.','Close the incident with a follow-up note once it is fixed.']
  rem=[dict(r) for r in c.execute('SELECT * FROM in_remedies WHERE incident=? ORDER BY created',(id,))]
  for r in rem:
   timeline.append(dict(at=r['created'],what=f"remediation proposed: {r['action']} {_name(c,r['project'])}"+(f" to revision {r['revision']}" if r['revision'] else '')))
   if r['decided']: timeline.append(dict(at=r['decided'],what=f"remediation {r['state']} by {r['decided_by']}: {r['result']}"))
 timeline.sort(key=lambda x:x['at'])
 return dict(id=inc['id'],state=inc['state'],projects=projects,evidence=evidence,suspected=suspected,runbook=runbook,remedies=rem,timeline=timeline,
             follow_up=inc['follow_up'],closed=inc['closed'],
             note='Evidence is what was observed; suspected causes are inferences to check. Nothing is changed until an owner approves a remediation.')
def _name(c,pid):
 r=c.execute('SELECT name FROM projects WHERE id=?',(pid,)).fetchone()
 return r['name'] if r else pid

def incidents_list(state: str='open'):
 """Admin: incidents (open, closed or all), newest first."""
 with connect() as c:
  q='SELECT id,state,projects,created,updated,closed FROM in_incidents'+('' if state=='all' else ' WHERE state=?')+' ORDER BY created DESC LIMIT 50'
  rows=c.execute(q,() if state=='all' else (state,)).fetchall()
  return dict(incidents=[dict(id=r['id'],state=r['state'],projects=[_name(c,p) for p in json.loads(r['projects'])],created=r['created'],closed=r['closed']) for r in rows])

def incident_remediation_propose(id: str,project_id: str,action: str,by: str='web'):
 """Admin: propose a remediation step for a project of the incident: pause (stop new hand-outs, merges and deploys for it) or restore (bring
 back its last healthy revision as a new revision; only when going back is known to be compatible). Nothing happens until it is approved."""
 if action not in ACTIONS: raise ValueError('action is pause or restore')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  inc=c.execute("SELECT * FROM in_incidents WHERE id=? AND state='open'",(id,)).fetchone()
  if not inc: raise ValueError('No such open incident')
  if project_id not in json.loads(inc['projects']): raise ValueError('That project is not part of this incident')
  rev=None; why='stops new hand-outs, merges and deploys for it while you look'
  if action=='restore':
   good,how=_healthy(c,project_id)
   if not good: raise ValueError('No healthy revision is known to bring back')
   cur=project(c,project_id)['revision']
   if good==cur: raise ValueError('The latest revision is the healthy one')
   from hubstore.release_guard import rg_compatible
   ok,w=rg_compatible(c,project_id,good,cur)
   if not ok: raise ValueError('Going back is not known to be safe: '+w)
   rev=good; why=f'brings back revision {good} ({how}) as a new revision on top of {cur}; {w}'
  if c.execute("SELECT 1 FROM in_remedies WHERE incident=? AND project=? AND action=? AND state='proposed'",(id,project_id,action)).fetchone(): raise ValueError('That step is already proposed')
  rid='rem_'+secrets.token_hex(5)
  c.execute('INSERT INTO in_remedies(id,incident,project,action,revision,state,why,created,by) VALUES(?,?,?,?,?,?,?,?,?)',(rid,id,project_id,action,rev,'proposed',why,now,str(by)[:64]))
 return dict(id=rid,incident=id,project=project_id,action=action,revision=rev,state='proposed',why=why)

def incident_remediation_approve(id: str,remedy: str,approve: bool=True,_actor=None):
 """Admin (the owner's, with a fresh sign-in): approve and carry out a proposed remediation step, or decline it (approve=false)."""
 if not isinstance(approve,bool): raise ValueError('approve is true or false')
 from hubstore.admins import admin_name
 from hubstore.lookups import _multi_user
 by=admin_name(_actor) if _actor else 'you'; now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if _multi_user(c) and _actor and (_actor.get('role') or '')!='owner': raise PermissionError('Only an owner approves a remediation')
  r=c.execute('SELECT * FROM in_remedies WHERE id=? AND incident=?',(remedy,id)).fetchone()
  if not r: raise ValueError('No such remediation step')
  if r['state']!='proposed': raise ValueError('That step was already decided')
  if not approve:
   c.execute("UPDATE in_remedies SET state='declined',decided=?,decided_by=?,result='declined' WHERE id=?",(now,by,remedy)); return dict(id=remedy,state='declined')
  c.execute("UPDATE in_remedies SET state='approving',decided=?,decided_by=? WHERE id=?",(now,by,remedy))
 try:
  if r['action']=='pause':
   from hubstore.automation_control import control_pause
   control_pause(r['project'],reason=f'Incident {id}',by=by); result='automation paused'
  else:
   from hubstore.revisions import restore_revision
   with connect() as c: cur=project(c,r['project'])['revision']
   got=restore_revision(r['project'],r['revision'],cur,summary=f'Incident {id}: bring back healthy revision {r["revision"]}',device='Incident workspace')
   result=f"revision {got.get('revision') if isinstance(got,dict) else '?'} saved with the files of revision {r['revision']}"
  state='done'
 except Exception as e: result=_cut(f'failed: {e}',300); state='failed'
 with connect() as c: c.execute('UPDATE in_remedies SET state=?,result=? WHERE id=?',(state,result,remedy))
 return dict(id=remedy,state=state,result=result)

def incident_close(id: str,follow_up: str,_actor=None):
 """Admin: close an incident with a follow-up note (what happened, what changes), kept with its timeline for review."""
 if not isinstance(follow_up,str) or len(follow_up.strip())<10: raise ValueError('Write a follow-up note (what happened and what changes)')
 from hubstore.admins import admin_name
 by=admin_name(_actor) if _actor else 'you'; now=time.time()
 with connect() as c:
  if not c.execute("UPDATE in_incidents SET state='closed',closed=?,closed_by=?,follow_up=?,updated=? WHERE id=? AND state='open'",(now,by,_cut(follow_up.strip(),4000),now,id)).rowcount:
   raise ValueError('No such open incident')
  c.execute("UPDATE in_remedies SET state='expired',result='the incident was closed' WHERE incident=? AND state='proposed'",(id,))
 return incident_get(id)
