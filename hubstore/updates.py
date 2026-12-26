"""Updates from GitHub, as the portal shows them (hub 1.48.0; docs/pending/ai-context-updates.md): Settings, Updates.

The updater that ships in the package (update.py, run on the computer that runs the hub, usually from a timer) does the
work: it checks GitHub, keeps this install's own changes, snapshots, installs and rolls back. It talks to this module only
through update_bridge.py (`docker compose exec -T hub python update_bridge.py state|report`): it reports what it found and
did, and asks what the owner chose. Where updates come from (the repository, a branch or releases) is set on that computer
in update.json, never here: the portal can say yes or no to what GitHub published, not point the hub somewhere else.

- One-person hub: the owner presses Install, or lets updates install by themselves.
- Multi-user hub: every update waits for a yes in the approvals inbox (kind update) from an owner, or also a security
  admin when the owner allows it; maintainers never decide updates. It can install only inside an install window.
- Conflicts (a file changed both on that computer and in the update) wait for an answer per file, or one for all.
New tables only (hub_update_requests, hub_update_reports) and two meta keys (updates, updates_state)."""
import json, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _multi_user
from hubstore.policy import Forbidden
from hubstore.approvals import approvals_decider, approvals_source

UP_CHECK_HOURS=(0,1,3,6,12,24); UP_INSTALL=('ask','auto'); UP_APPROVERS=('owners','owners_security')
UP_DEFAULTS=dict(check_hours=6,install='ask',window_start=None,window_end=None,approvers='owners')
UP_OPEN=('waiting','approved','conflicts','installing'); UP_REPORTS_KEPT=200; UP_SEEN_LATE=3600; UP_DETAIL_MAX=20000
UP_EVENTS=('checked','conflicts','installing','installed','rolled_back','rollback_failed','rolled_back_by_hand')
UP_AUTO_BY='Installs by itself (Settings, Updates)'
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS hub_update_requests(id TEXT PRIMARY KEY,created REAL NOT NULL,target_key TEXT NOT NULL,target TEXT NOT NULL,'
           "state TEXT NOT NULL,asked_by TEXT NOT NULL,decided_by TEXT NOT NULL DEFAULT '',decided_at REAL,result TEXT NOT NULL DEFAULT '',"
           "choices TEXT NOT NULL DEFAULT '{}',conflicts TEXT NOT NULL DEFAULT '[]',updated REAL NOT NULL)")
 c.execute('CREATE TABLE IF NOT EXISTS hub_update_reports(id INTEGER PRIMARY KEY,at REAL NOT NULL,event TEXT NOT NULL,target_key TEXT NOT NULL,'
           "request TEXT NOT NULL DEFAULT '',detail TEXT NOT NULL)")

def _up_meta(c,key):
 r=c.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
 try: v=json.loads(r['value']) if r else {}
 except (TypeError,ValueError): v={}
 return v if isinstance(v,dict) else {}
def _up_put(c,key,value): c.execute('INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)',(key,json.dumps(value,sort_keys=True)))
def _up_settings(c):
 s=dict(UP_DEFAULTS,**{k:v for k,v in _up_meta(c,'updates').items() if k in UP_DEFAULTS})
 if _multi_user(c): s['install']='ask'   # a multi-user hub always waits for a yes
 return s
def _up_json(text):
 try: return json.loads(text)
 except (TypeError,ValueError): return {}
def _up_request(r):
 if not r: return None
 d=dict(r); d['target']=json.loads(d['target']); d['choices']=json.loads(d['choices']); d['conflicts']=json.loads(d['conflicts'])
 return d
def _up_open(c,key=None):
 q='SELECT * FROM hub_update_requests WHERE state IN (%s)'%','.join('?'*len(UP_OPEN))
 rows=c.execute(q+(' AND target_key=?' if key else '')+' ORDER BY created DESC',(*UP_OPEN,*((key,) if key else ()))).fetchall()
 return [_up_request(r) for r in rows]
def _up_label(target):
 v=(target or {}).get('version') or {}
 version=v.get('version') or ''
 return (target or {}).get('name') or version or 'an update', version
def _up_what(target):
 name,version=_up_label(target)
 return f'install {name}'+(f' ({version})' if version and version not in name else '')

# ---- the portal ------------------------------------------------------------------------------------------------------------------------
def updates_status():
 """Admin (portal): Settings, Updates. What is installed and where updates come from (as the updater on the hub's computer
 last said), the update GitHub has now (available), the request for it (waiting for a yes, approved, stopped on conflicts,
 installing), the available update you declined or that failed (declined: later checks offer it again only after update_check_now with
 again), the settings and the latest results. seen is when the updater last talked to the hub: never, or long ago,
 means its timer is not set up (UPDATING.md)."""
 with connect() as c:
  state=_up_meta(c,'updates_state'); multi=_multi_user(c)
  req=(_up_open(c) or [None])[0]
  last=_up_request(c.execute('SELECT * FROM hub_update_requests ORDER BY created DESC LIMIT 1').fetchone()) if not req else None
  history=[dict(r,detail=_up_json(r['detail'])) for r in c.execute('SELECT at,event,target_key,request,detail FROM hub_update_reports ORDER BY at DESC,id DESC LIMIT 15')]
 seen=state.get('seen') or 0
 from hubstore.release_notes import _rel_current
 return dict(mode='multi' if multi else 'single',version=_rel_current(),settings=_up_settings_view(),options=dict(check_hours=list(UP_CHECK_HOURS),install=list(UP_INSTALL),approvers=list(UP_APPROVERS)),
  updater=dict(seen=seen or None,late=not seen or time.time()-seen>max(UP_SEEN_LATE,(state.get('check_hours') or 6)*3600*2),last_check=state.get('last_check'),
   source=state.get('source') or {},installed=state.get('installed') or {},check_asked=bool(state.get('check_now'))),
  available=state.get('available'),request=req,history=history,
  declined=last if last and last['state'] in ('declined','failed') and (state.get('available') or {}).get('key')==last['target_key'] else None)
def _up_settings_view():
 with connect() as c: return _up_settings(c)
def updates_settings_set(check_hours: int=None,install: str='',window_start: int=None,window_end: int=None,approvers: str=''):
 """Admin (portal), fresh sign-in only: how often the updater checks GitHub (hours: 0, 1, 3, 6, 12 or 24; 0 = only when asked),
 whether a one-person hub installs updates by itself (install: auto) or asks (ask), and on a multi-user hub the install window
 (window_start and window_end, hours 0 to 23 on the hub computer's clock; equal = any time) and who may approve an update
 (approvers: owners, or owners_security to let security admins approve too). Where updates come from is not set here."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_up_meta(c,'updates'); multi=_multi_user(c)
  if check_hours is not None:
   if check_hours not in UP_CHECK_HOURS: raise ValueError('check_hours must be one of '+', '.join(map(str,UP_CHECK_HOURS)))
   s['check_hours']=check_hours
  if install:
   if install not in UP_INSTALL: raise ValueError('install must be ask or auto')
   if install=='auto' and multi: raise ValueError('On a multi-user hub every update waits for a yes in Settings, Approvals')
   s['install']=install
  if approvers:
   if approvers not in UP_APPROVERS: raise ValueError('approvers must be owners or owners_security')
   s['approvers']=approvers
  for k,v in (('window_start',window_start),('window_end',window_end)):
   if v is None: continue
   if v!=-1 and (not isinstance(v,int) or isinstance(v,bool) or not 0<=v<=23): raise ValueError(f'{k} must be an hour from 0 to 23 (-1 clears it)')
   s[k]=None if v==-1 else v
  _up_put(c,'updates',s)
 return _up_settings_view()
def update_check_now(again: bool=False):
 """Admin (portal): ask the updater to check GitHub at its next pass (its timer runs every few minutes). An update you declined, or one
 that failed and was rolled back, is not offered again by later checks; again true offers it once more."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  st=_up_meta(c,'updates_state'); st['check_now']=True; st['check_asked_at']=time.time(); _up_put(c,'updates_state',st)
  if again: c.execute("UPDATE hub_update_requests SET state='superseded',updated=? WHERE state IN ('declined','failed')",(time.time(),))
 return dict(asked=True,seen=st.get('seen'))
def update_choose(id: str,path: str='',choice: str='',prefer: str=''):
 """Admin (portal), fresh sign-in only: answer a conflict of an update that stopped on files changed both on the hub's computer and
 in the update: for one file (path, choice mine or theirs), or for every one at once (prefer mine or theirs). Once every conflict has
 an answer, the approved update installs at the updater's next pass."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  req=_up_request(c.execute('SELECT * FROM hub_update_requests WHERE id=?',(id,)).fetchone())
  if not req or req['state'] not in ('conflicts','waiting') or not req['conflicts']: raise ValueError('No update is waiting on conflicts with that id')
  ch=req['choices']; paths=ch.setdefault('paths',{})
  if prefer:
   if prefer not in ('mine','theirs',''): raise ValueError('prefer must be mine or theirs')
   ch['prefer']=prefer
  elif path:
   if path not in {x['path'] for x in req['conflicts']}: raise ValueError('That file is not one of this update\'s conflicts')
   if choice not in ('mine','theirs'): raise ValueError('choice must be mine or theirs')
   paths[path]=choice
  else: raise ValueError('Name a file and a choice, or prefer for all')
  done=ch.get('prefer') or all(x['path'] in paths for x in req['conflicts'])
  state=req['state'] if req['state']=='waiting' else 'approved' if done else 'conflicts'
  c.execute('UPDATE hub_update_requests SET choices=?,state=?,updated=? WHERE id=?',(json.dumps(ch),state,time.time(),id))
 return dict(id=id,state=state,choices=ch)

# ---- the approvals inbox (hubstore/approvals.py) ---------------------------------------------------------------------------------------
def update_items():
 """Updates waiting for a yes, as approvals inbox items (kind update)."""
 with connect() as c:
  rows=[_up_request(r) for r in c.execute("SELECT * FROM hub_update_requests WHERE state='waiting' ORDER BY created")]
  src=_up_meta(c,'updates_state').get('source') or {}
 where=f"from github.com/{src['repo']}" if src.get('repo') else ''
 return [dict(id='update:'+r['id'],project='',project_name='This hub',what=_up_what(r['target']),asked_by=r['asked_by'],at=r['created'],
  summary=where,decide=['approve','decline'],target=r['target']) for r in rows]
def _up_may_decide(c,actor):
 if not actor or actor.get('role')=='owner': return
 if actor.get('role')=='security' and _up_settings(c)['approvers']=='owners_security': return
 raise Forbidden('Only an owner approves hub updates'+('' if actor.get('role')!='security' else ': the owner can let security admins approve them too (Settings, Updates)'))
def update_decide(ref,decision,by,actor=None):
 """approvals._approve and _decline: an owner's (or allowed security admin's) yes or no to a waiting update."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _up_may_decide(c,actor)
  req=_up_request(c.execute("SELECT * FROM hub_update_requests WHERE id=? AND state='waiting'",(ref,)).fetchone())
  if not req: raise ValueError('No such request waiting for your yes: it may have been decided already')
  c.execute('UPDATE hub_update_requests SET state=?,decided_by=?,decided_at=?,updated=? WHERE id=?',
            ('approved' if decision=='approved' else 'declined',_cut(by,120),time.time(),time.time(),ref))
 return dict(id='update:'+ref,kind='update',project='',what=_up_what(req['target']),asked_by=req['asked_by'])

# ---- the updater's side (update_bridge.py) ---------------------------------------------------------------------------------------------
def bridge_state():
 """What the updater asks at each pass: the settings, the hub mode, whether a check was asked for, and the approved update (its
 target key, and the answers to its conflicts)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  st=_up_meta(c,'updates_state'); st['seen']=time.time(); _up_put(c,'updates_state',st)
  approved=next((r for r in _up_open(c) if r['state']=='approved'),None)
  out=dict(settings=_up_settings(c),mode='multi' if _multi_user(c) else 'single',check_now=bool(st.get('check_now')),approved=None)
 if approved:
  out['approved']=dict(id=approved['id'],target=approved['target_key'],prefer=approved['choices'].get('prefer',''),choices=approved['choices'].get('paths',{}))
 return out
def _up_clean(value,depth=0):
 """Only plain JSON values, with short strings, from the updater's report."""
 if isinstance(value,str): return _cut(value,500)
 if isinstance(value,bool) or value is None or isinstance(value,(int,float)): return value
 if depth>4: return None
 if isinstance(value,list): return [_up_clean(v,depth+1) for v in value[:200]]
 if isinstance(value,dict): return {_cut(str(k),80):_up_clean(v,depth+1) for k,v in list(value.items())[:60]}
 return None
def bridge_report(report):
 """One report from the updater (an event of UP_EVENTS with what it found or did). Returns bridge_state() after taking it."""
 report=_up_clean(report if isinstance(report,dict) else {})
 event=report.get('event')
 if event not in UP_EVENTS: raise ValueError('Unknown update event')
 target=report.get('target') if isinstance(report.get('target'),dict) else {}
 key=str(target.get('key') or ''); now=time.time(); alert=None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  st=_up_meta(c,'updates_state'); st['seen']=now
  req=next((r for r in _up_open(c) if r['id']==report.get('request')),None) or next(iter(_up_open(c,key) if key else []),None)
  if event=='checked':
   st.update(last_check=now,check_now=False,installed=report.get('installed') or st.get('installed') or {},source=report.get('source') or st.get('source') or {},
             check_hours=_up_settings(c)['check_hours'])
   if report.get('available') and key:
    st['available']=target
    for r in _up_open(c):
     if r['target_key']!=key: c.execute("UPDATE hub_update_requests SET state='superseded',updated=? WHERE id=?",(now,r['id']))
    last=c.execute('SELECT state FROM hub_update_requests WHERE target_key=? ORDER BY created DESC LIMIT 1',(key,)).fetchone()
    if not _up_open(c,key) and not (last and last['state'] in ('declined','failed')):   # declined or failed: offered again only on request
     auto=_up_settings(c)['install']=='auto'
     c.execute('INSERT INTO hub_update_requests(id,created,target_key,target,state,asked_by,decided_by,decided_at,updated) VALUES(?,?,?,?,?,?,?,?,?)',
               (secrets.token_hex(8),now,key,json.dumps(target),'approved' if auto else 'waiting','Update check',UP_AUTO_BY if auto else '',now if auto else None,now))
     alert=('An update is ready' if not auto else 'An update will install',f"{_up_label(target)[0]}"+('' if auto else ': install it in Settings, Updates' if not _multi_user(c) else ': it waits for a yes in Settings, Approvals'))
   else:
    st['available']=None
    c.execute("UPDATE hub_update_requests SET state='superseded',updated=? WHERE state IN ('waiting','approved','conflicts')",(now,))
  elif req and event=='conflicts':   # an update nobody approved yet (the updater run by hand) keeps waiting for its yes, with its conflicts listed
   c.execute('UPDATE hub_update_requests SET state=?,conflicts=?,updated=? WHERE id=?',('waiting' if req['state']=='waiting' else 'conflicts',
             json.dumps(report.get('conflicts') or []),now,req['id']))
   alert=('An update needs your answer',f"{_up_label(target)[0]}: {len(report.get('conflicts') or [])} file(s) were changed on the hub's computer and in the update (Settings, Updates)")
  elif req and event=='installing':
   c.execute("UPDATE hub_update_requests SET state='installing',updated=? WHERE id=?",(now,req['id']))
  elif event=='installed':
   st.update(available=None,installed=(target.get('version') or st.get('installed') or {}))
   if req: c.execute("UPDATE hub_update_requests SET state='installed',result=?,updated=? WHERE id=?",(json.dumps(report.get('summary') or {}),now,req['id']))
   alert=('Hub updated',f"{_up_label(target)[0]} is installed and healthy")
  elif event in ('rolled_back','rollback_failed'):
   if req: c.execute("UPDATE hub_update_requests SET state='failed',result=?,updated=? WHERE id=?",(_cut(str(report.get('message') or ''),500),now,req['id']))
   alert=('Hub update failed' if event=='rolled_back' else 'Hub update failed and was not undone',
          f"{_up_label(target)[0]}: "+('the old version runs again' if event=='rolled_back' else 'see UPDATING.md on the hub computer'))
  elif event=='rolled_back_by_hand':
   st['installed']=target.get('version') or st.get('installed') or {}
  _up_put(c,'updates_state',st)
  detail=json.dumps(report)
  if len(detail)>UP_DETAIL_MAX: detail=json.dumps(dict(event=event,target={k:target.get(k) for k in ('key','name','kind','ref')},message=report.get('message',''),cut=True))
  c.execute('INSERT INTO hub_update_reports(at,event,target_key,request,detail) VALUES(?,?,?,?,?)',(now,event,key,(req or {}).get('id',''),detail))
  c.execute('DELETE FROM hub_update_reports WHERE id NOT IN (SELECT id FROM hub_update_reports ORDER BY at DESC,id DESC LIMIT ?)',(UP_REPORTS_KEPT,))
 _up_after(event,target,report,alert)
 return bridge_state()
def _up_after(event,target,report,alert):
 """The alert and the audit trail entry for a report; neither may stop the updater."""
 try:
  from hubstore.notify_send import notify_event
  if alert: notify_event('updates',*alert,also=('approvals',) if alert[0]=='An update is ready' else (),open='#settings/updates')
 except Exception: pass
 if event in ('checked','installing'): return
 try:
  from hubstore.audit_trail import audit_trail_record
  audit_trail_record('hub_update','ok' if event in ('installed','conflicts','rolled_back_by_hand') else 'failed',key='',key_label='Updater on the hub computer',
   target=_up_label(target)[0],detail=dict(event=event,version=(target.get('version') or {}).get('version',''),ref=target.get('key',''),message=report.get('message','')))
 except Exception: pass

approvals_source('update',update_items); approvals_decider('update',update_decide)
